<?php
// One-time "Connect X" page for the automatic posting (scripts/social_post.py).
//
// X's developer console can only make tokens without image permission (media.write), so this
// page runs X's normal sign-in (OAuth 2.0 with PKCE) and asks for it. Visit
// https://bulgariainnumbers.eu/x-connect/ while logged in to X as the site's account, approve,
// and the tokens are saved beside public_html in social-data/x-token.json, where the daily
// pipeline picks them up. A token for any other X account is refused, so a stranger who opens
// this page cannot replace ours.
//
// The app's client id and secret come from social-data/x-app.json, which the deploy step writes
// from GitHub secrets. Nothing secret is in this file.

const X_ACCOUNT = 'BGinNumbers';
const X_SCOPES = 'tweet.read tweet.write users.read media.write offline.access';
const X_REDIRECT = 'https://bulgariainnumbers.eu/x-connect/';

header('X-Robots-Tag: noindex');
header('Cache-Control: no-store');

function xc_dir(): string {
    $root = rtrim((string)($_SERVER['DOCUMENT_ROOT'] ?? ''), '/');
    return $root === '' ? '' : dirname($root) . '/social-data';
}

function xc_read(string $file): array {
    if (!is_readable($file)) return [];
    $d = json_decode((string)file_get_contents($file), true);
    return is_array($d) ? $d : [];
}

function xc_write(string $file, array $data): bool {
    $tmp = $file . '.tmp';
    if (file_put_contents($tmp, json_encode($data), LOCK_EX) === false) return false;
    @chmod($tmp, 0600);
    return rename($tmp, $file);
}

function xc_b64url(string $bin): string {
    return rtrim(strtr(base64_encode($bin), '+/', '-_'), '=');
}

function xc_http(string $method, string $url, array $headers, ?string $body = null): array {
    if (function_exists('curl_init')) {
        $ch = curl_init($url);
        curl_setopt_array($ch, [CURLOPT_CUSTOMREQUEST => $method, CURLOPT_RETURNTRANSFER => true,
            CURLOPT_HTTPHEADER => $headers, CURLOPT_TIMEOUT => 30]);
        if ($body !== null) curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
        $out = curl_exec($ch);
        $code = (int)curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
        curl_close($ch);
    } else {
        $ctx = stream_context_create(['http' => ['method' => $method, 'header' => implode("\r\n", $headers),
            'content' => $body ?? '', 'ignore_errors' => true, 'timeout' => 30]]);
        $out = @file_get_contents($url, false, $ctx);
        $code = 0;
        foreach ($http_response_header ?? [] as $h) {
            if (preg_match('#^HTTP/\S+ (\d+)#', $h, $m)) $code = (int)$m[1];
        }
    }
    $json = json_decode((string)$out, true);
    return [$code, is_array($json) ? $json : ['raw' => substr((string)$out, 0, 300)]];
}

function xc_page(string $title, string $msg): void {
    echo '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
        . '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' . htmlspecialchars($title)
        . '</title><style>body{font:18px/1.5 system-ui,sans-serif;max-width:560px;margin:64px auto;padding:0 20px;color:#111}'
        . 'a.button{display:inline-block;background:#2338D4;color:#fff;padding:12px 20px;text-decoration:none;border-radius:4px}</style>'
        . '</head><body><h1>' . htmlspecialchars($title) . '</h1>' . $msg . '</body></html>';
    exit;
}

$dir = xc_dir();
$app = $dir ? xc_read("$dir/x-app.json") : [];
if (empty($app['client_id']) || empty($app['client_secret'])) {
    xc_page('Not ready', '<p>The X app keys have not reached the server yet. Add the X_CLIENT_ID and '
        . 'X_CLIENT_SECRET secrets on GitHub and let the daily update run once.</p>');
}
$pending_file = "$dir/x-pending.json";

// Step 2: X sends the visitor back here with a code.
if (isset($_GET['code'], $_GET['state'])) {
    $pending = xc_read($pending_file);
    @unlink($pending_file);
    if (empty($pending['state']) || !hash_equals($pending['state'], (string)$_GET['state'])
        || time() - (int)($pending['at'] ?? 0) > 600) {
        xc_page('Please start again', '<p>This sign-in link has expired or was already used.</p>'
            . '<p><a class="button" href="./">Connect X again</a></p>');
    }
    [$code, $tok] = xc_http('POST', 'https://api.x.com/2/oauth2/token', [
        'Content-Type: application/x-www-form-urlencoded',
        'Authorization: Basic ' . base64_encode($app['client_id'] . ':' . $app['client_secret']),
    ], http_build_query(['grant_type' => 'authorization_code', 'code' => (string)$_GET['code'],
        'redirect_uri' => X_REDIRECT, 'code_verifier' => $pending['verifier'], 'client_id' => $app['client_id']]));
    if ($code !== 200 || empty($tok['access_token']) || empty($tok['refresh_token'])) {
        xc_page('X did not accept the sign-in', '<p>X answered ' . $code . ': '
            . htmlspecialchars(json_encode($tok)) . '</p><p><a class="button" href="./">Try again</a></p>');
    }
    [$code, $me] = xc_http('GET', 'https://api.x.com/2/users/me', ['Authorization: Bearer ' . $tok['access_token']]);
    $user = (string)($me['data']['username'] ?? '');
    if (strcasecmp($user, X_ACCOUNT) !== 0) {
        xc_page('Wrong account', '<p>You signed in as @' . htmlspecialchars($user ?: 'unknown')
            . '. Only @' . X_ACCOUNT . ' can be connected. Log out of X, log in as @' . X_ACCOUNT
            . ' and try again.</p><p><a class="button" href="./">Try again</a></p>');
    }
    $saved = ['seed' => 'connect', 'account' => $user, 'scope' => (string)($tok['scope'] ?? ''),
        'access_token' => $tok['access_token'], 'refresh_token' => $tok['refresh_token'],
        'expires_at' => time() + (int)($tok['expires_in'] ?? 7200), 'connected_at' => gmdate('c')];
    if (!xc_write("$dir/x-token.json", $saved)) {
        xc_page('Could not save', '<p>Signed in, but the server could not save the token.</p>');
    }
    // X reports the media.write grant as "media" in some answers, so accept either.
    $images = preg_match('/(^|\s)media(\.write)?(\s|$)/', $saved['scope']) === 1;
    xc_page('X is connected', '<p>The daily update will now post as @' . htmlspecialchars($user) . '.</p>'
        . '<p>Permissions: ' . htmlspecialchars($saved['scope']) . '.</p>'
        . ($images ? '<p>Images are allowed, so posts will carry the chart.</p>'
                   : '<p>X did not grant image permission, so posts will use a link instead.</p>'));
}

if (isset($_GET['error'])) {
    xc_page('Not connected', '<p>X said: ' . htmlspecialchars((string)$_GET['error']) . '.</p>'
        . '<p><a class="button" href="./">Try again</a></p>');
}

// Step 1: send the visitor to X to approve.
if (isset($_GET['go'])) {
    $verifier = xc_b64url(random_bytes(48));
    $state = xc_b64url(random_bytes(24));
    if (!is_dir($dir)) @mkdir($dir, 0700, true);
    xc_write($pending_file, ['state' => $state, 'verifier' => $verifier, 'at' => time()]);
    $q = http_build_query(['response_type' => 'code', 'client_id' => $app['client_id'],
        'redirect_uri' => X_REDIRECT, 'scope' => X_SCOPES, 'state' => $state,
        'code_challenge' => xc_b64url(hash('sha256', $verifier, true)), 'code_challenge_method' => 'S256'],
        '', '&', PHP_QUERY_RFC3986);
    header('Location: https://x.com/i/oauth2/authorize?' . $q, true, 303);
    exit;
}

$cur = xc_read("$dir/x-token.json");
$status = !empty($cur['account'])
    ? '<p>Currently connected: @' . htmlspecialchars($cur['account']) . ' since '
      . htmlspecialchars($cur['connected_at'] ?? '') . ' (' . htmlspecialchars($cur['scope'] ?? '') . ').</p>'
    : '<p>Not connected through this page yet.</p>';
xc_page('Connect X', '<p>Log in to X as @' . X_ACCOUNT . ' first, then press the button and approve.</p>'
    . $status . '<p><a class="button" href="./?go=1">Connect @' . X_ACCOUNT . '</a></p>');
