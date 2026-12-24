<?php
/**
 * Demo data for LinkUp.
 *
 * Creates an admin account (admin, password from ADMIN_PASSWORD or admin123) plus a handful of demo users,
 * each with the password from DEMO_PASSWORD, or "password". Also builds a small social graph, posts and
 * likes. Called automatically on first run, or explicitly via setup.php.
 */

declare(strict_types=1);

function seed_users(): array
{
    return [
        ['jordan-price', 'Jordan Price', 'VP of Product at NorthStar Labs | ex-Google | Building things people love', ['Thrilled to announce that our team just crossed 1 million active users! This milestone belongs to every single person who believed in the vision. Grateful and just getting started. 🚀', 'The best product managers I\'ve worked with all share one trait: they say \'no\' more than they say \'yes\'. Focus is a feature.', 'Reflecting on a lesson from early in my career: your network isn\'t who you know, it\'s who knows what you\'re good at.']],
        ['priya-nair', 'Priya Nair', 'Data Scientist | ML & Analytics | Speaker | Mentor', ['A model that\'s 95% accurate can still be useless if the 5% it misses are the cases that matter. Context beats metrics every time.', 'I mentor three early-career data scientists and honestly I learn as much from them as they do from me. Reverse mentorship is underrated.']],
        ['marcus-hire', 'Marcus Bell', 'Senior Technical Recruiter | We\'re hiring! | Connecting talent with opportunity', ['We have 12 open engineering roles this quarter. If you\'re a backend engineer looking for your next challenge, my inbox is open. Referrals welcome!', 'Candidates: a thoughtful 3-line message beats a generic \'I\'m interested\' every time. Show me you read the role.']],
        ['elena-founder', 'Elena Duarte', 'Founder & CEO at Brightpath | Angel Investor | Forbes 30 Under 30', ['Fundraising is 90% rejection. The founders who make it aren\'t the ones who never hear \'no\' — they\'re the ones who keep dialing.', 'We just closed our Series A. Beyond grateful to our investors, our team, and our customers. The real work starts now.']],
        ['sam-designs', 'Sam Okafor', 'Product Designer | Design Systems | Ex-agency, now in-house', ['Good design is invisible. If users are noticing your interface, something has probably gone wrong.', 'Portfolio tip: show your thinking, not just the pretty final screens. Anyone can make a dribbble shot. Show the messy middle.']],
    ];
}


function seed_run(PDO $pdo): void
{
    $now    = time();
    $colors = ['#1d9bf0', '#e0245e', '#17bf63', '#794bc4', '#f45d22', '#0a66c2', '#f7b928'];
    $reciprocal = in_array(PLATFORM_EDGE, ['friend', 'connect'], true);
    // The Facebook-style platform stores the descriptive line as a bio rather
    // than a headline. It is identified by its 'friend' relationship type so
    // this stays correct regardless of the platform's display name.
    $isBio = (PLATFORM_EDGE === 'friend');

    // ---- admin account --------------------------------------------------
    // INSERT IGNORE so this is safe to re-run after reset-exercise.php, which
    // preserves administrator accounts.
    $stmt = $pdo->prepare(
        "INSERT IGNORE INTO users(username, display_name, pw_hash, headline, bio,
                           avatar_color, is_admin, created_at)
         VALUES(?, ?, ?, ?, ?, ?, 1, ?)"
    );
    $stmt->execute([
        'admin', 'Administrator', password_hash(getenv('ADMIN_PASSWORD') ?: 'admin123', PASSWORD_DEFAULT),
        'Platform administrator', 'Training environment admin account.',
        '#555555', $now,
    ]);

    // ---- demo users + their posts --------------------------------------
    $users = seed_users();
    $createdIds = [];
    $insUser = $pdo->prepare(
        "INSERT INTO users(username, display_name, pw_hash, headline, bio,
                           avatar_color, created_at)
         VALUES(?, ?, ?, ?, ?, ?, ?)"
    );
    $insPost = $pdo->prepare(
        "INSERT INTO posts(user_id, content, created_at) VALUES(?, ?, ?)"
    );
    foreach ($users as $i => $u) {
        [$uname, $display, $headline, $posts] = $u;
        $insUser->execute([
            $uname,
            $display,
            password_hash(getenv('DEMO_PASSWORD') ?: 'password', PASSWORD_DEFAULT),
            $isBio ? '' : $headline,
            $isBio ? $headline : '',
            $colors[$i % count($colors)],
            $now - $i * 3600,
        ]);
        $uid = (int) $pdo->lastInsertId();
        $createdIds[] = $uid;
        foreach ($posts as $j => $content) {
            $insPost->execute([$uid, $content, $now - ($i * 3600) - ($j * 600)]);
        }
    }

    // ---- social graph: everyone links to the next two people -----------
    $insEdge = $pdo->prepare(
        "INSERT IGNORE INTO edges(follower_id, followee_id, created_at) VALUES(?, ?, ?)"
    );
    $n = count($createdIds);
    foreach ($createdIds as $idx => $uid) {
        foreach ([1, 2] as $offset) {
            $target = $createdIds[($idx + $offset) % $n];
            if ($target === $uid) {
                continue;
            }
            $insEdge->execute([$uid, $target, $now]);
            if ($reciprocal) {
                $insEdge->execute([$target, $uid, $now]);
            }
        }
    }

    // ---- scatter some likes --------------------------------------------
    $postIds = $pdo->query("SELECT id FROM posts")->fetchAll(PDO::FETCH_COLUMN);
    $insLike = $pdo->prepare(
        "INSERT IGNORE INTO likes(user_id, post_id, created_at) VALUES(?, ?, ?)"
    );
    foreach ($createdIds as $uid) {
        $pool = $postIds;
        shuffle($pool);
        foreach (array_slice($pool, 0, min(4, count($pool))) as $pid) {
            $insLike->execute([$uid, (int) $pid, $now]);
        }
    }

    // ---- companies + company posts + followers (LinkUp only) -----------
    if (PLATFORM_EDGE === 'connect') {
        $dir = upload_dir();
        if (!is_dir($dir)) { @mkdir($dir, 0775, true); }
        $insCo = $pdo->prepare(
            "INSERT INTO companies(slug, name, industry, tagline, about, logo, location, website, owner_id, created_at)
             VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
        );
        $insCoPost = $pdo->prepare(
            "INSERT INTO posts(user_id, company_id, content, created_at) VALUES(?, ?, ?, ?)"
        );
        $insFollow = $pdo->prepare(
            "INSERT IGNORE INTO company_followers(user_id, company_id, created_at) VALUES(?, ?, ?)"
        );
        $companyIds = [];
        $ci = 0;
        $ownerCount = max(1, count($createdIds));
        foreach (linkup_companies() as $co) {
            $ownerId = $createdIds[$ci % $ownerCount];
            $slug = company_unique_slug($pdo, slugify($co['name']));
            $logo = 'uploads/logo-' . ($ci + 1) . '.svg';
            linkup_write_logo($dir . '/logo-' . ($ci + 1) . '.svg', $co['name'], $co['color']);
            $insCo->execute([
                $slug, $co['name'], $co['industry'], $co['tagline'], $co['about'],
                $logo, $co['location'], $co['website'], $ownerId, $now - $ci * 7200,
            ]);
            $cid = (int) $pdo->lastInsertId();
            $companyIds[] = $cid;
            $j = 0;
            foreach ($co['posts'] as $content) {
                $insCoPost->execute([$ownerId, $cid, $content, $now - $ci * 7200 - $j * 1800]);
                $j++;
            }
            $ci++;
        }
        foreach ($createdIds as $k => $uid) {
            foreach ($companyIds as $m => $cid) {
                if (($k + $m) % 2 === 0) {
                    $insFollow->execute([$uid, $cid, $now]);
                }
            }
        }
    }

    // ---- the exercises' region: its people, its organisations and what they've posted
    $pdo->exec('UPDATE posts SET starter = 1');
    require_once __DIR__ . '/world.php';
    world_seed($pdo);

    if (PHP_SAPI === 'cli') {
        echo "  Seeded demo data for " . PLATFORM_NAME . ".\n";
    }
}

function linkup_write_logo(string $path, string $name, string $color): void
{
    $parts = preg_split('/\s+/', trim($name));
    $mono = strtoupper(substr($parts[0], 0, 1) . (isset($parts[1]) ? substr($parts[1], 0, 1) : ''));
    $mono = htmlspecialchars($mono, ENT_QUOTES);
    $svg = '<svg xmlns="http://www.w3.org/2000/svg" width="240" height="240" viewBox="0 0 240 240">'
        . '<rect width="240" height="240" rx="28" fill="' . $color . '"/>'
        . '<text x="120" y="128" font-family="Arial, sans-serif" font-size="104" font-weight="bold" '
        . 'fill="#ffffff" text-anchor="middle" dominant-baseline="central">' . $mono . '</text></svg>';
    @file_put_contents($path, $svg);
}

function linkup_companies(): array
{
    return [
        ['name' => 'Aurora Health Group', 'industry' => 'Hospital & Health Care',
         'tagline' => 'Better care, closer to home.', 'location' => 'Wellington',
         'website' => 'aurorahealth.example.nz', 'color' => '#0a7d33',
         'about' => 'Aurora Health Group runs community clinics and telehealth services across Aotearoa, focused on making everyday healthcare easier to reach.',
         'posts' => [
            'We are hiring! Aurora Health is looking for registered nurses across our Wellington and Hutt Valley clinics. If you care about community health, we would love to hear from you.',
            'Our new telehealth service is now live, giving patients same-day virtual appointments. A big thank you to the team who made it happen.',
         ]],
        ['name' => 'Kōwhai Energy', 'industry' => 'Renewables & Environment',
         'tagline' => 'Powering Aotearoa with clean energy.', 'location' => 'Christchurch',
         'website' => 'kowhaienergy.example.nz', 'color' => '#087f5b',
         'about' => 'Kōwhai Energy develops solar and wind projects and helps homes and businesses make the switch to renewable power.',
         'posts' => [
            'Milestone reached: our South Island solar farms now generate enough clean energy to power 20,000 homes. Proud of what this team has built.',
            'Thinking about solar for your business? Our new guide breaks down the numbers. Follow the page for more energy tips.',
         ]],
        ['name' => 'Southern Cross Logistics', 'industry' => 'Transportation & Logistics',
         'tagline' => 'Moving New Zealand forward.', 'location' => 'Auckland',
         'website' => 'scl.example.nz', 'color' => '#c2410c',
         'about' => 'Southern Cross Logistics provides freight, warehousing and last-mile delivery from Cape Reinga to Bluff.',
         'posts' => [
            'We have opened a new distribution hub in Hamilton, cutting delivery times to the central North Island. Welcome to the 40 new team members joining us there.',
            'Supply chains are only as strong as the people in them. Thank you to our drivers and warehouse crews for keeping the country moving.',
         ]],
        ['name' => 'Fernmark Financial', 'industry' => 'Financial Services',
         'tagline' => 'Smart money, made simple.', 'location' => 'Wellington',
         'website' => 'fernmark.example.nz', 'color' => '#6f42c1',
         'about' => 'Fernmark Financial offers KiwiSaver, lending and everyday banking built around clear advice and no jargon.',
         'posts' => [
            'Financial wellbeing webinar next week: join our advisers for a free session on budgeting and getting the most from your KiwiSaver.',
            'We are growing our advice team. If you are a financial adviser who puts clients first, check out our open roles.',
         ]],
        ['name' => 'Tui Digital', 'industry' => 'Software Development',
         'tagline' => 'Building tools people love.', 'location' => 'Dunedin',
         'website' => 'tuidigital.example.nz', 'color' => '#0a66c2',
         'about' => 'Tui Digital is a product studio designing and building web and mobile apps for New Zealand organisations.',
         'posts' => [
            'We just shipped version 3.0 of our flagship product, with a faster interface and a long-awaited dark mode. Read more on our blog.',
            'Engineering roles open: we are looking for full-stack developers who enjoy shipping and mentoring. Remote-friendly within NZ.',
         ]],
        ['name' => 'Harbour & Co', 'industry' => 'Management Consulting',
         'tagline' => 'Strategy that sticks.', 'location' => 'Auckland',
         'website' => 'harbourco.example.nz', 'color' => '#334155',
         'about' => 'Harbour & Co is a boutique consultancy helping leaders with strategy, operations and change.',
         'posts' => [
            'New report: our latest research looks at how mid-sized firms are approaching AI adoption. Follow the page to get the full download.',
            'We are proud to welcome three new consultants to the Harbour & Co team this month.',
         ]],
        ['name' => 'Manaaki Foods', 'industry' => 'Food & Beverage',
         'tagline' => 'Good kai, made with care.', 'location' => 'Tauranga',
         'website' => 'manaakifoods.example.nz', 'color' => '#d6336c',
         'about' => 'Manaaki Foods produces sustainably sourced snacks and pantry staples stocked in supermarkets nationwide.',
         'posts' => [
            'Our new range of plant-based snacks hits shelves this month. Keep an eye out in the chilled aisle.',
            'Sustainability update: all our packaging is now recyclable or compostable. A small step, but an important one.',
         ]],
    ];
}
