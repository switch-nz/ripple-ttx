<?php
/**
 * Demo content for "things".
 *
 * Creates an admin account (admin, password from ADMIN_PASSWORD or admin123), a set of generic news articles
 * across every section (each with a generated hero image), the exercises' local news from local-news.php, and two Things
 * Quizzes. Runs automatically on first request, or explicitly via setup.php.
 */

declare(strict_types=1);

function things_category_colors(string $cat): array
{
    $map = [
        'National'     => ['#b3261e', '#7a1512'],
        'World'        => ['#1f6feb', '#0b3d91'],
        'Politics'     => ['#6f42c1', '#3d2477'],
        'Business'     => ['#0a7d33', '#064d20'],
        'Sport'        => ['#e8590c', '#a5380a'],
        'Entertainment'=> ['#d6336c', '#8a1c46'],
        'Technology'   => ['#0b7285', '#073b45'],
        'Life & Style' => ['#087f5b', '#053d2c'],
    ];
    return $map[$cat] ?? ['#444444', '#222222'];
}

function things_write_hero(string $path, string $label): void
{
    [$c1, $c2] = things_category_colors($label);
    $lbl = htmlspecialchars($label, ENT_QUOTES);
    $svg = '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675">'
        . '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        . '<stop offset="0" stop-color="' . $c1 . '"/>'
        . '<stop offset="1" stop-color="' . $c2 . '"/></linearGradient></defs>'
        . '<rect width="1200" height="675" fill="url(#g)"/>'
        . '<circle cx="1010" cy="150" r="230" fill="#ffffff" opacity="0.06"/>'
        . '<circle cx="240" cy="560" r="180" fill="#000000" opacity="0.08"/>'
        . '<text x="64" y="96" font-family="Georgia, \'Times New Roman\', serif" font-size="44" '
        . 'font-weight="bold" fill="#ffffff" opacity="0.95">things</text>'
        . '<text x="64" y="600" font-family="Georgia, \'Times New Roman\', serif" font-size="72" '
        . 'fill="#ffffff" opacity="0.95">' . $lbl . '</text>'
        . '</svg>';
    @file_put_contents($path, $svg);
}

function things_articles(): array
{
    return [
        ['National', 'Council unveils plan to plant one million native trees by 2030', 'Ashleigh Moana',
         'The regional council says the decade-long programme will restore wetlands, cut erosion and create hundreds of local jobs.',
         [
            'A regional council has announced an ambitious plan to plant one million native trees over the next six years, in what it is calling the largest restoration effort in the area\u2019s history.',
            'Under the plan, degraded farmland and riverbanks will be replanted with natives such as k\u0101nuka, harakeke and t\u014dtara, with the first 50,000 seedlings due to go in the ground this winter.',
            'A council spokesperson said the programme would be delivered in partnership with local iwi, schools and volunteer groups, and was expected to create around 300 seasonal jobs at its peak.',
            'Environmental groups welcomed the announcement but urged the council to guarantee long-term funding so the new plantings are maintained beyond the initial rollout.',
         ]],
        ['National', 'Commuters face delays as new rail timetable rolls out', 'Tom Whitaker',
         'Transport officials say early-morning services are the most affected while the network beds in the changes.',
         [
            'Rail commuters are being warned to allow extra time this week as a new timetable takes effect across the metropolitan network.',
            'Officials say the changes are designed to improve reliability in the long run, but acknowledge that some early-morning services have been running behind schedule during the transition.',
            'Passengers are encouraged to check the latest departure information before travelling and to consider off-peak services where possible.',
         ]],
        ['World', 'Global summit ends with pledge to boost renewable energy', 'Things world desk',
         'Delegates from more than 90 countries agreed to a non-binding target to triple renewable capacity within the decade.',
         [
            'A major international summit has wrapped up with delegates agreeing to a headline pledge to significantly expand renewable energy capacity over the coming years.',
            'The agreement, described by organisers as a milestone, sets a collective ambition to triple installed renewable capacity, though it stops short of binding individual nations to specific targets.',
            'Analysts said the real test would be whether the commitments are matched by domestic policy and investment in the months ahead.',
         ]],
        ['World', 'Coastal city trials floating gardens to combat flooding', 'Priya Sharma',
         'Engineers hope the pilot will offer a low-cost way to absorb storm surges while greening the waterfront.',
         [
            'A coastal city has begun trialling a network of floating gardens in its harbour as part of an effort to reduce the impact of increasingly frequent flooding.',
            'The interlocking platforms are planted with hardy grasses and reeds intended to absorb wave energy and soak up excess water during storms.',
            'If the pilot proves successful, officials say the concept could be scaled up along vulnerable stretches of the coastline.',
         ]],
        ['Politics', 'Parliament debates changes to small-business tax rules', 'Marcus Reid',
         'Supporters say the reforms will ease compliance costs; critics warn of a hit to public revenue.',
         [
            'Members of Parliament have begun debating a package of changes to the way small businesses file and pay tax, in a session that stretched late into the evening.',
            'Backers of the reforms argue they will cut paperwork and free up time for owner-operators, while opponents have questioned the long-term cost to the public purse.',
            'The bill is expected to progress to a select committee, where business groups and unions will have the chance to make submissions.',
         ]],
        ['Politics', 'Local body elections: what you need to know before you vote', 'Ella Ngata',
         'Voting papers are being posted out this month, with results due in early October.',
         [
            'Local body elections are just weeks away, and voting papers will soon be arriving in letterboxes around the country.',
            'Voters will elect mayors, councillors and local board members who make decisions on everything from rates and roading to libraries and parks.',
            'Officials are reminding residents to check that their enrolment details are up to date, and to post their completed papers well before the deadline.',
         ]],
        ['Business', 'Retail spending steadies after a soft start to the year', 'Jordan Price',
         'Figures suggest cautious optimism among households, with hospitality leading the modest rebound.',
         [
            'New figures show retail spending has steadied following a subdued start to the year, offering a glimmer of optimism for the sector.',
            'Hospitality and grocery categories led the modest lift, while big-ticket purchases such as furniture and appliances remained soft.',
            'Economists cautioned that one month\u2019s data does not make a trend, but said the numbers were broadly encouraging.',
         ]],
        ['Business', 'Startup scene buzzes as local firm lands major investment', 'Nadia Osei',
         'The agri-tech company plans to double its workforce after securing a significant funding round.',
         [
            'A homegrown agri-tech startup has secured a major investment round, in a boost for the local technology scene.',
            'The company, which builds sensors to help farmers monitor soil health, says the funding will allow it to double its workforce and expand overseas.',
            'Its founders credited a supportive local ecosystem and a strong export story for attracting investor interest.',
         ]],
        ['Sport', 'Underdogs stun favourites in cup thriller', 'Danny Fifita',
         'A last-minute try sealed a famous comeback in front of a sell-out home crowd.',
         [
            'It was a night the home fans will not forget in a hurry, as the competition\u2019s underdogs pulled off a stunning comeback to topple the tournament favourites.',
            'Trailing for much of the match, the home side clawed their way back before a dramatic last-minute try sealed the win to send the sell-out crowd into raptures.',
            'The coach praised his players\u2019 resilience, saying the team had \u201cnever stopped believing\u201d even when the scoreboard looked bleak.',
         ]],
        ['Sport', 'Rising teen swimmer breaks national age-group record', 'Sam Taylor',
         'The 15-year-old shaved almost a second off a mark that had stood for a decade.',
         [
            'A teenage swimmer has announced herself on the national stage by smashing an age-group record that had stood for more than ten years.',
            'The 15-year-old touched the wall almost a full second inside the previous mark, drawing warm applause from the poolside crowd.',
            'Her coach said the swim was the reward for years of early-morning training, and hinted at bigger goals on the horizon.',
         ]],
        ['Entertainment', 'Local film picks up top prize at international festival', 'Harriet Lowe',
         'The coming-of-age drama, shot on a modest budget, has won praise for its heartfelt storytelling.',
         [
            'A locally made film has taken out a top award at a major international festival, in a proud moment for the country\u2019s screen industry.',
            'The coming-of-age drama, shot on a modest budget in a small town, was singled out by judges for its heartfelt performances and authentic sense of place.',
            'The director said the recognition was a testament to a passionate cast and crew who \u201cpoured their hearts\u201d into the project.',
         ]],
        ['Entertainment', 'Summer festival line-up revealed to fan excitement', 'Kade Wilson',
         'Organisers promise the biggest event yet, with a mix of international headliners and local acts.',
         [
            'Music fans have plenty to look forward to after organisers unveiled the line-up for this summer\u2019s flagship festival.',
            'The programme features a blend of international headliners and homegrown talent spread across multiple stages over a long weekend.',
            'Organisers said demand had been strong, and encouraged fans to secure tickets early to avoid missing out.',
         ]],
        ['Technology', 'Schools trial locally built learning app in the classroom', 'Priya Nair',
         'Teachers say the tool helps tailor lessons, but some parents have raised questions about screen time.',
         [
            'A group of schools has begun trialling a locally developed learning app designed to help teachers tailor lessons to individual students.',
            'Early feedback from educators has been positive, with several noting that the tool makes it easier to track progress and spot where pupils are struggling.',
            'Some parents, however, have raised questions about screen time, prompting the developers to add tighter controls and offline activities.',
         ]],
        ['Technology', 'Fibre rollout reaches remote communities', 'Leon Carter',
         'The final stage of the network will connect thousands of rural households for the first time.',
         [
            'Thousands of rural households are set to get fast internet for the first time as the final stage of a nationwide fibre rollout gets underway.',
            'Providers say the work involves laying hundreds of kilometres of cable across challenging terrain to reach some of the most remote communities.',
            'Residents in affected areas welcomed the news, saying reliable connectivity would make a real difference for work, study and staying in touch.',
         ]],
        ['Life & Style', 'The humble pie makes a gourmet comeback', 'Chef Tom Baker',
         'From venison to vegan fillings, bakeries around the country are reinventing a lunchtime classic.',
         [
            'It is a lunchtime staple, but the humble pie is enjoying a gourmet revival, with bakeries reinventing the classic in creative new ways.',
            'Fillings now range from slow-cooked venison and craft-beer beef to plant-based options catering to a growing appetite for meat-free fare.',
            'Bakers say the trick to a great pie remains the same as ever: good pastry, a generous filling and plenty of care.',
         ]],
        ['Life & Style', 'Five weekend walks to welcome the change of season', 'Ashleigh Moana',
         'Whether you want a gentle stroll or a lung-busting climb, there is a track here for you.',
         [
            'With the change of season upon us, there is no better time to lace up your boots and explore some of the region\u2019s best walking tracks.',
            'From gentle coastal strolls suitable for the whole family to more demanding climbs rewarded with sweeping views, there is something for every level of fitness.',
            'As always, walkers are reminded to check the forecast, tell someone their plans and pack for changeable weather.',
         ]],
    ];
}

function things_quizzes(): array
{
    return [
        ['Things Quiz: General knowledge', [
            ['What is the capital city of New Zealand?', ['Auckland', 'Wellington', 'Christchurch', 'Hamilton'], 1,
             'Wellington has been New Zealand\u2019s capital since 1865.'],
            ['Which flightless, nocturnal native bird is a national symbol of New Zealand?', ['Kea', 'T\u016b\u012b', 'Kiwi', 'Weka'], 2,
             'The kiwi is so iconic that New Zealanders are often nicknamed "Kiwis".'],
            ['What is the M\u0101ori name for New Zealand?', ['Aotearoa', 'Rangitoto', 'Waitangi', 'Aoraki'], 0,
             'Aotearoa is commonly translated as "the land of the long white cloud".'],
            ['Which is the highest mountain in New Zealand?', ['Mt Taranaki', 'Aoraki / Mt Cook', 'Mt Ruapehu', 'Mt Tasman'], 1,
             'Aoraki / Mt Cook stands about 3,724 metres tall.'],
            ['In which year was the Treaty of Waitangi signed?', ['1820', '1840', '1860', '1907'], 1,
             'The Treaty was first signed on 6 February 1840.'],
            ['What is the largest lake in New Zealand?', ['Lake Wakatipu', 'Lake Te Anau', 'Lake Taup\u014d', 'Lake Rotorua'], 2,
             'Lake Taup\u014d sits in the caldera of a large volcano.'],
            ['Which city is nicknamed the "Garden City"?', ['Dunedin', 'Christchurch', 'Nelson', 'Napier'], 1,
             'Christchurch earned the name for its many parks and gardens.'],
            ['The Southern Alps run the length of which island?', ['North Island', 'South Island', 'Stewart Island', 'Chatham Island'], 1,
             'The Southern Alps form the backbone of the South Island.'],
            ['What is the nickname of New Zealand\u2019s national rugby union team?', ['All Blacks', 'Kiwis', 'Black Caps', 'Silver Ferns'], 0,
             'The Kiwis play rugby league, the Black Caps cricket and the Silver Ferns netball.'],
            ['Which native tree is known for its distinctive silver-backed fern frond?', ['P\u014dhutukawa', 'Silver fern', 'Kauri', 'Cabbage tree'], 1,
             'The silver fern is a widely recognised national emblem.'],
        ]],
        ['Things Quiz: World & science', [
            ['Which planet is known as the Red Planet?', ['Venus', 'Mars', 'Jupiter', 'Mercury'], 1,
             'Mars looks red because of iron oxide (rust) on its surface.'],
            ['Who wrote the play "Romeo and Juliet"?', ['Charles Dickens', 'William Shakespeare', 'Jane Austen', 'Mark Twain'], 1,
             'Shakespeare wrote the tragedy in the 1590s.'],
            ['What is the chemical symbol for gold?', ['Go', 'Gd', 'Au', 'Ag'], 2,
             'Au comes from the Latin "aurum". Ag is silver.'],
            ['Which is the largest ocean on Earth by area?', ['Atlantic', 'Indian', 'Arctic', 'Pacific'], 3,
             'The Pacific Ocean is larger than all the land on Earth combined.'],
            ['How many continents are there on Earth?', ['Five', 'Six', 'Seven', 'Eight'], 2,
             'The seven continents include Australia/Oceania and Antarctica.'],
            ['What is the tallest animal in the world?', ['Elephant', 'Giraffe', 'Ostrich', 'Horse'], 1,
             'A giraffe can stand around 5\u20136 metres tall.'],
            ['Which country hosted the first modern Olympic Games in 1896?', ['France', 'Greece', 'Italy', 'United States'], 1,
             'The first modern Games were held in Athens, Greece.'],
            ['What gas do plants mainly absorb from the air for photosynthesis?', ['Oxygen', 'Nitrogen', 'Carbon dioxide', 'Hydrogen'], 2,
             'Plants take in carbon dioxide and release oxygen.'],
            ['Who painted the Mona Lisa?', ['Vincent van Gogh', 'Pablo Picasso', 'Leonardo da Vinci', 'Claude Monet'], 2,
             'Leonardo da Vinci painted it in the early 1500s.'],
            ['What is the largest animal known to have lived on Earth?', ['African elephant', 'Blue whale', 'Giraffe', 'Great white shark'], 1,
             'The blue whale can grow to around 30 metres long.'],
        ]],
    ];
}

function seed_run(PDO $pdo): void
{
    $now = time();

    // ---- admin account --------------------------------------------------
    // Ignored after reset-exercise.php, which keeps the administrators and their passwords
    $stmt = $pdo->prepare("INSERT IGNORE INTO admins(username, pw_hash, created_at) VALUES(?, ?, ?)");
    $stmt->execute(['admin', password_hash(getenv('ADMIN_PASSWORD') ?: 'admin123', PASSWORD_DEFAULT), $now]);

    set_setting($pdo, 'seeded_at', (string) $now);

    // ---- articles + generated hero images -------------------------------
    $dir = upload_dir();
    if (!is_dir($dir)) {
        @mkdir($dir, 0775, true);
    }
    $ins = $pdo->prepare(
        "INSERT INTO articles(slug, title, category, summary, body, image, byline,
                              published, created_at, updated_at, starter)
         VALUES(?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 1)"
    );
    // Local news first, then the general stories, which are spread over the days around it
    require_once __DIR__ . '/local-news.php';
    $stories = things_local_news();
    foreach (things_articles() as $n => $a) {
        $stories[] = [5 + $n * 7, ...$a];
    }
    $i = 0;
    foreach ($stories as $a) {
        [$hours, $category, $title, $byline, $summary, $paras] = $a;
        $body = implode("\n\n", array_map('things_decode', $paras));
        $img = 'uploads/seed-' . ($i + 1) . '.svg';
        things_write_hero($dir . '/seed-' . ($i + 1) . '.svg', $category);
        $ts = $now - $hours * 3600;
        $ins->execute([
            unique_slug($pdo, slugify(things_decode($title))),
            things_decode($title), $category, things_decode($summary), $body, $img, $byline,
            $ts, $ts,
        ]);
        $i++;
    }

    // ---- quizzes --------------------------------------------------------
    $iq = $pdo->prepare("INSERT INTO quizzes(title, published, created_at) VALUES(?, 1, ?)");
    $iqq = $pdo->prepare(
        "INSERT INTO quiz_questions(quiz_id, position, question, options, correct, explanation)
         VALUES(?, ?, ?, ?, ?, ?)"
    );
    $qi = 0;
    foreach (things_quizzes() as $quiz) {
        [$title, $questions] = $quiz;
        $iq->execute([things_decode($title), $now - $qi * 86400]);
        $quizId = (int) $pdo->lastInsertId();
        $pos = 0;
        foreach ($questions as $q) {
            [$question, $options, $correct, $explanation] = $q;
            $opts = array_map('things_decode', $options);
            $iqq->execute([
                $quizId, $pos, things_decode($question), json_encode($opts),
                (int) $correct, things_decode($explanation),
            ]);
            $pos++;
        }
        $qi++;
    }

    if (PHP_SAPI === 'cli') {
        echo "  Seeded " . count($stories) . " articles and "
            . count(things_quizzes()) . " quizzes for " . SITE_NAME . ".\n";
    }
}

/**
 * The article/quiz text above uses \uXXXX escapes so the source stays ASCII.
 * This decodes them to real UTF-8 at seed time.
 */
function things_decode(string $s): string
{
    return preg_replace_callback('/\\\\u([0-9a-fA-F]{4})/', function ($m) {
        return mb_convert_encoding(pack('n', hexdec($m[1])), 'UTF-8', 'UTF-16BE');
    }, $s);
}
