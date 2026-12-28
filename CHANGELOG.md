# Changelog

## 0.18.7
Server and its panel only: the game plugins, the apworld and the seeds are the same as
in 0.18.4. This is the last version to download by hand: unzip it next to the old folder
and it offers to copy your save.
- Updates: when a newer version is out, the server asks at start whether to install it
  (yes, no, or don't ask again), and the panel shows a card with an **Update now**
  button. It downloads the release from GitHub, checks it, replaces the server's files
  and starts again. The save and your settings stay, and if any step fails everything is
  put back. The panel checks for one, and turns the question on or off, under
  Game setup. Only for the Windows and Linux packages, not for a copy of the repository.
- Error reports: when the game freezes and restarts, or the server fails, the panel
  shows a card over any window with a box, **Upload error logs automatically**. Ticking
  it sends that log too, not only the next ones. The same box is now always in view
  under Game setup. Until then nothing leaves: it waits in
  `server/logs/unsent-reports.json`.
- Error reports: on Windows machines missing a root certificate (the ones 0.18.3 fixed
  for Archipelago rooms) a report could not be sent. One that can't be sent is now kept
  and goes with the next one.
- Error reports: starting a career in a scenario the seed has not unlocked is no
  longer reported as an error. The panel still says why it was refused.

## 0.18.6
Server only: the game plugins, the apworld and the seeds are the same as in 0.18.4.
Keep your `server/data` folder.
- Legend Races: "No ongoing race events" after playing on the official server. The
  official game gets a new data version with every event; back on this server the
  game downloads this server's older version again at the title screen, which
  overwrites `master.mdb` and with it the dates that keep the Legend ladder running.
  They were only set when the server started. They are now set again at every login,
  so the Legend Race is there right after the download. Checked with the game:
  0.18.5 shows no race events, this version shows the save's Legend Race.
- Data version: the server now ships the official one of 2026-12-24 (10009000), so
  a game that is up to date with the official server downloads nothing here. It also
  no longer names an older version than the one the game reports. The game does not always report its real one, so the download above can
  still happen; it no longer breaks anything.
- Legend Races: a real event announced in the game's data is no longer offered as the
  ladder's "next" event.

## 0.18.5
Server panel only: the game plugins, the apworld and the seeds are the same as in
0.18.4. Keep your `server/data` folder.
- Setup: Check files says whether the game's two plugins are the ones from this
  release. While they are older ones, the Archipelago window warns at the top, with a
  Fix button.

## 0.18.4
**After updating, close the game and press Fix in the panel's Archipelago window**:
both game plugins changed, and players who already had them keep the old ones until
then. Keep your `server/data` folder.
- Setup: Fix also replaces an older `hachimi_redirect.dll`. It only installed it when
  it was missing, and Check files said the old one was fine.
- Error reports: a new box in the panel's Archipelago window, **off unless you tick
  it**. With it on, a freeze or a server error is sent to the developer by itself,
  with the end of both logs. Names, account ids, the room and passwords are taken out
  first, and `server/logs/last-report.json` shows what was sent. With it off nothing
  is sent, but the panel still says what froze.
- Privacy: `server.log`, and the zip from **Download logs**, held the password of the
  Archipelago room. The log no longer gets it, and the zip hides it and the
  names, account ids and room lines of older logs too.

Server and both game plugins. Found or checked in the real client, except the
Takarazuka Kinen, Zenno Rob Roy, infirmary, debut list and gate fixes, which
were checked with simulated careers and, for the last three, official ones.
- Team Trials: a player who had never edited the team froze after the first race.
  The server formed a team when the opponents were listed, and the game kept the
  one it got at login. The team is formed at login now, and a match already stuck
  there loads and continues.
- New accounts: after moving to a new server folder, the game was sent through the
  whole tutorial instead of the home screen, and hung on its first concert. It is
  skipped now, also for an account already stuck in it.
- Friends: a second request for the friends list (friend/load) was always refused.
  The friends screen itself uses another one and already worked. Found with
  simulated requests, not in the real client.
- Profile: setting your trainer birthday was refused, because the server expected
  another date format.
- Story: losing a story race was answered with an error. It ends without a reward now
  and the episode stays open to try again.
- Career: the 10,000 Monies and 1,050 Support Pts shown at the end of a career were
  never saved. They are now, and giving up a career no longer announces them. The
  same reply told the game that a limited shop was open and gave another club's
  points; both are the player's own now. Found with simulated careers. The amounts
  come from the only official career ending we have.
- Story events: event 1011 failed to open, because its mission dates are stored as
  numbers. Found with simulated requests, not in the real client.
- Races: Rice Shower froze before the classic year Takarazuka Kinen, and the career
  would not load again. Some trainees have their own copy of a race and the server
  offered the common one. The same mistake affected that race for Mejiro McQueen,
  Mejiro Ryan and Ines Fujin, and the classic year Satsuki Sho (Mejiro Ardan),
  Japan Cup (Narita Brian) and Arima Kinen (Mejiro Bright). A career stuck there
  loads and continues.
- Career: Zenno Rob Roy's races always failed on the server, which sent another race
  in their place. They run now, with her Hero's Brilliance bonus in the senior year
  Arima Kinen.
- Career: the infirmary is closed on race days, as on the official server. With a
  bad condition it stayed open and let you skip a goal race; skipping a finals race
  left a career that never ended.
- Races: the list before the debut shows only your trainee's debut, not every
  trainee's.
- Races: a field smaller than the course fills gates 1 to n, without empty numbers.
- Trackblazer: a Rival Race froze on a white screen after View Results. The
  announced rival was often not among the runners. She always runs now, and a
  career already stuck on such a race continues.
- Trackblazer: the Twinkle Star Climax runs the 15 rivals of the standings
  screen in all three races, and no longer freezes on the last one. Trying a
  race again replaces its points instead of adding them twice.
- Plugin: when the game dies on a frozen screen after an error, it goes back to
  the title screen by itself in about two seconds. The career resumes from there.
- Plugin: a new account skips the Terms, country and birth month dialogs on the
  private server.
- Unity Cup: the opposing team's runners carry the name of the team you picked,
  and your runners carry your trainer name instead of "Trainer".
- Archipelago: a dropped connection to a TLS room reconnects over TLS instead of
  falling back to a plain one.
- Grand Live: the bond multiplier setting was applied twice to the friend card's
  training bond.

## 0.18.3
Server only.
- Archipelago: connecting to a room on archipelago.gg could fail on Windows
  with "did not receive a valid HTTP response". The secure connection failed
  first (Python only trusts the certificates Windows has already cached) and
  the retry without TLS hid the reason. The server now ships its own
  certificate list, and the panel shows the error of the secure attempt.

## 0.18.2
Server only. Fixes from a full run's bug list (thanks WgGrizzy):
- Trackblazer: the Twinkle Star Climax froze on its second race. The result
  of a Climax race told the game it was already back at training.
- Career: the Races button is off on the finale's in-between turns (73, 75,
  77) as on the official server; a finals race could be entered out of turn.
- Career: pressing Effects on "Yeehaw! Party Tonight" (and four other cards'
  events) showed a blank panel and could lock the run: the event hinted a skill
  Global does not have. A career saved with that hint is cleaned on load.
- Archipelago: the seed's starting trainees show up as soon as the server
  connects; the game kept a new account's five until its next restart.
- Setup: master.mdb is also looked for under AppData\LocalLow\Cygames\Umamusume.
- Career: buying a gold skill replaces its white one, and ◎ replaces ○, as on
  the official server. Both used to stay on the trainee.
- Races: checked against every skill in the game data. Now working: 114th
  Time's the Charm and Red-Hot Discipline! (duration that grows), Lyrical
  Journey, Firelight and Luck Runs My Way (effect that scales), Catch 'Em Off
  Guard / Oppression (triggered by a rival's recovery skill), the Grand Masters
  Wisdom/Blessing skills (+1% per skill learned, up to 20%), the event skills
  tied to a rival in the field, and skills that re-trigger up to three times.
  Still not right: Certain Victory's "not passed for a while" trigger and the
  second part of Engines LIT!.
- Career races: the trainee's wins and fans reach the race, so the skills that
  scale with them stop running at their lowest step.
- Career: a parent in an alternate outfit passes down its own unique skill; a
  hint for a skill Global does not have yet (five cards gave one) is skipped.
- Training numbers checked against official careers. URA Finale and Unity Cup
  previews matched 608 of 1276, now 1273 of 1273 (mood was read one step high,
  cards at max level, scouted teammates not counted); Grand Live 50,833 of
  122,011, now 121,968 of 121,987, with the songs' bonus on its own line as the
  game shows it. Trackblazer uses the same line.
- Career races: fans grow with the winning margin (up to 9%) and when the
  trainee's unique fires; Hot Topic no longer multiplies them; a reward that
  crosses 1200 halves only the part above it.
- Bond: Charming and Hot Topic add their +2 in trainings, events and
  appraisals.
- Grand Live: token values and colours, lesson sizes, concert results, stats
  and fans, 2nd-5th place and goal race rewards, reporter coverage and "New
  Supporters!" follow the official careers.
- Unity Cup: team bonus past 1200 and its energy are shown and paid as on the
  official server.
- Trackblazer: Rival Races show up on normal turns (they never did) and pay a
  hint or +5 to two stats; not winning the Climax gives "The Dream Goes On";
  race offers in the shop last 3 turns; 5 copies per item at most; a weaker
  item is not wasted while a stronger one is active.
- Trackblazer: the shop goes on sale (10% or 20% off the regular stock of a
  window) from the fifth shop on, at the rate seen in real careers.
- Events: Master Trainer, Looking Good, "A Dream? A Spell? Or a Revelation?"
  and Lovely Racing Weather give their bonus as often as the official server
  does instead of always; Muddy Heroes gives bond +5.
- Transferring a veteran no longer un-completes missions she had earned.
- Club: donating items pays Club Points. Receiving requested items, idle
  career, transfer and veteran lists answer with the fields the official server
  sends.
- Career: an alternate outfit starts with its own unique skill (Festival Inari
  One had the original's), and 1-2 star trainees get theirs at the right level.
- Career: the fifth date of a pal card (Tazuna, Riko, Light Hello, Kiryuin SR)
  plays; it used to end the turn with nothing at 4/5.
- Career: the reply to an event carries `select_index`, which the Raffle Time
  draw reads; the choice preview shows the rewards of scenario events that bring
  their own choices (Light Hello's "Every Bit of Effort Counts").
- URA Finale: the game is told Happy Meek's real duel level (it always saw 1 or
  4), and the duel prediction marks were upside down.
- Grand Live: "Closer Together" is the plain event below 16 songs and shows its
  five rewards from 16; the year-end event teaches the normal Girls' Legend U
  below 18 songs (the special one from 18) and pays its 50 SP.
- Support cards: limit breaking with crystals to 2LB, 3LB or MLB failed with a
  communication error (the request names the level to reach, not how many).
- Team Trials: a team made by the tutorial crashed the next visit.
- Archipelago: "It's a New Day" only after an item that needs the game to log in
  again (cards, tickets, crystals, trainees, scenarios), not after every item.

## 0.18.1
- APWorld: the cards released on Global since October are in the pool. Twelve
  SSR supports (30126-30137, Yamanin Zephyr to Progenitors and Guides) and ten
  trainees (Narita Brian [Ravenous Wolf], Mejiro Ryan [Marguerite Latte], Ines
  Fujin [Melt Your Heart], Shinko Windy, Mr. C.B., Daitaku Helios, Twin Turbo,
  Satono Diamond [Jade's Prosperity], Kitasan Black [Crane's Ambition], Hokko
  Tarumae). `support_count` goes to 134, `trainee_count` to 113. The new
  supports count as an average SSR in logic until they are rated. Needs a seed
  made with the 0.18.1 APWorld; older seeds are unchanged.

## 0.18.0
- New scenario: Grand Masters. `Scenario: Grand Masters` item, "Finish a Grand
  Masters career", its five rank checks and, with `g1_per_scenario`, its 34 G1
  checks; `starting_scenario: grand_masters`. Needs a seed made with the 0.18.0
  APWorld: older seeds keep their four scenarios (and their goal) as they were.
- Grand Masters follows the official Global server where it differs from JP:
  fragment offers only on the commands you can use (601-605 in camp) and none
  while a wisdom waits, the wisdom's table and effect stay until the turn ends,
  one level-up banner for every facility that rose, the appraisal and ending
  events with their own ids and timing, the race field already in the reply that
  announces a Grand Masters race, no race command on turns 73-77.
- Grand Masters training numbers match the official server on eight recorded
  careers (3255 commands: gains, fragment bonus and failure rate): Light Hello's
  energy discount, the energy refund of a wisdom capped by the energy missing,
  group cards rainbowing under Pure Passion, the knowledge goddess chosen
  between the last two fragments only.
- Training, every scenario: the cards whose bonus depends on fans, energy, bond
  total, cards in the facility or facility level now apply it, Slow Metabolism
  takes its point of Speed, and "speed skills owned" counts by skill icon.
- Skill evolution (Global has it since Grand Masters): the conditions and their
  progress show in every career, in any scenario, and the evolutions picked on
  the spark screen replace the gold skills on the veteran. Eleven conditions
  that name a career event the game titles differently count as met.
- `client_config.json` lists scenario 5 and the current resource version
  (10008810, game 1.36.0).
- Career: an event that follows a race's result is sent with the race-result
  timing (3), as the official server does, in every scenario.
- Game setup: a clean install (no Hachimi yet) is recognised by the game's .exe,
  so the Game folder box accepts it and Fix installs Hachimi there.

## 0.17.2
- Game setup: Fix failed with "HTTP Error 404" on `hachimi_redirect.dll` because
  the upstream download is gone. The server package now carries the file, and a
  repo checkout downloads it from this project's release.
- Game setup: when the panel says "game not found", a Game folder box lets you
  paste the game's folder instead of starting the server with `--game-dir`.
- Career: the JBC races (Ladies' Classic, Sprint, Classic) are listed with the
  venue's own program ids, like the official server. Entering one froze the game
  and the career could not be resumed.
- Career: the Predictions button on the race list got an empty field and left
  the turn stuck until a restart. It now shows a simulated field. Server only:
  the APWorld and the plugin are the 0.17.0 ones.

## 0.17.1
- Team Trials: a match interrupted on the results screen (game closed or frozen)
  can be resumed. The replayed `start` response came back without the team and
  opponent copies, so the client failed and Team Trials stayed locked for the
  rest of the seed.
- Team Trials: filler runners get unique ids, the runners carry the same
  `npc_type` and `single_mode_chara_id` as on the official server, and the MVP
  is the top scorer's character on a win and nobody on a loss.
- Career races: the filler runners wear their own outfit (`mob_data.dress_id`)
  instead of a placeholder. Server only: the APWorld and the plugin are the
  0.17.0 ones.

## 0.17.0
- New options `fan_check_step` and `fan_check_max`: a fan check every N fans up
  to M (default every 250k up to 3M, as before). 100000 and 5000000 give 50 fan
  checks instead of 12, so big YAMLs have room for their items. Needs the new
  server too (it reads the seed's fan checks from slot data); older seeds keep
  working.

## 0.16.15
- `overflow_to_pool`: the items that no check can take now move to start inventory
  in `fill_hook`, with the exact free checks of the whole multiworld. In 0.16.14 a
  world that locks checks later in `pre_fill` could still leave 2 items of other
  players unplaced (they were dropped with a warning). APWorld only.

## 0.16.14
- `overflow_to_pool` is now on by default: the items that do not fit in a slot's
  own checks are sent to other players, and only the ones the whole multiworld
  has no free check for become start inventory. Set it to false for the old
  behaviour (all of them start inventory). The fallback now runs in `pre_fill`,
  after every world has finished its items: in 0.16.13 a room could still end with
  2 items unplaced. APWorld only.

## 0.16.13
- `overflow_to_pool` no longer fails when the multiworld has no room: the items
  that no check can take (a solo seed, a small room) go to start inventory and
  the rest are still sent to other players. APWorld only again.

## 0.16.12
- New option `overflow_to_pool` (default false, nothing changes). On, the items
  that do not fit in the slot's own checks go into the item pool and land in
  other players' checks instead of becoming start inventory. Useful in a big
  multiworld; generation fails if the rest of it has no free checks for them.
  Only the APWorld changes: the server and DLL are the same as 0.16.11.

## 0.16.11
- The panel's Archipelago > Game setup **Fix** now installs Hachimi Edge (pinned
  v0.33.1, checked against its SHA-256; your game's `cri_mana_vpx.dll` is kept as
  `cri_mana_vpx.dll.orig`) and downloads `hachimi_redirect.dll` (also checked against a pinned SHA-256) itself, instead of
  only saying "install Hachimi". An existing Hachimi is never overwritten. When the
  game folder can't be found it says to start the launcher with `--game-dir`.

## 0.16.10
- Every trophy is now granted on login, on new accounts and existing saves, so
  the race skip button is there in career from the start (the client only
  offers it for races whose trophy you hold). The trophy room shows them too.

## 0.16.9
- Fixed: after playing a daily Legend Race, every login failed with
  "Could not receive parameters from server" until the server was fixed.
  (`daily_legend_race_record` is a map on the wire; serving it as a populated
  list broke the client's login response parsing.)

## 0.16.8
- Updating no longer loses your save: when you unzip a new release next to the
  old one, the launcher offers to copy the save (and the Archipelago room
  settings) from the older server folder.
- Fixed: a game that already had an account (from an older server folder)
  started the real tutorial on a new server folder and hung on an endless
  loading screen at its race. That account is now made with the tutorial
  skipped.

## 0.16.7
- Fixed: when the game resent the end of a race (a slow or lost reply), the
  server advanced the turn a second time and you lost a turn. It now re-serves
  the same reply. A resent race result after that no longer credits a second,
  made-up win (1000 fans and an extra race in the history).

## 0.16.6
- Fixed: a borrowed (friend) support card played at your own copy's level
  (limit break 0, level 1 when you don't own it) instead of the lender's MLB
  copy. It now keeps the lender's level, at career start and in training: its
  unique effect counted as zero before.

## 0.16.5
- Fixed: Trackblazer froze on a white screen after the last Climax race (after
  the concert prompt). The reply announced the Climax song, which the game
  doesn't take there. A career already stuck there goes on after updating.
- Every Concert Theater song is unlocked from the first login, so no career
  reply ever announces one again (the same announcement also went out on the
  URA, Unity Cup and Grand Live finals).
- Panel: when the server crashes on a request or refuses a career or race
  request, the Archipelago window shows it with Report a bug and Download logs.
- Panel: starting a career in a scenario the seed hasn't unlocked yet says so
  (the game only shows a generic error).

## 0.16.4
- Panel: until the game has logged in once, the Archipelago window says the game
  server is running and what to do next (open the game with the redirect set to
  https://127.0.0.1:8443 and log in; that one account plays the seed). It goes
  away by itself once the game logs in.
- Panel: the Report a bug and Download logs buttons look like the other buttons.

## 0.16.3
- The server packages bring their own Python (3.12, portable): nothing to install
  first. A newer system Python (3.15) failed to install the server's packages
  ("Failed to build 'apsw-sqlite3mc' ... Checksums do not match"); this avoids it.
  Unzip the new package to a new folder (or let it be: an old environment made by
  another Python is made again on the next start).
- The launcher numbers its steps ([1/5] Python environment ... [5/5] Starting the
  server) and, when something fails, says the server did not start and where to
  send the window's text.
- Each seed draws its own Legend Race rivals: a random uma for every rung, of the
  same distance and ground as before, so the ladder changes from seed to seed.
- Fixed: adding a trained veteran from the panel broke the game's login ("could
  not receive parameters").
- Panel: links to the website (uma.5maple.com) and its bug report form.

## 0.16.2
- The default goal is legend_race now: beat the SS+ Legend Race rival. It asks for
  a uma that really races (skills, stamina, the right build), so far more of your
  cards matter than when only the rank score counts. rank_score and the others
  are still there.
- Windows: double-click start-global.bat (or start-jp.bat) to start the server.
  Windows blocks running a downloaded .ps1 directly ("cannot be loaded"); the .bat
  runs it without touching your PowerShell settings.

## 0.16.1
- Team Trials checks never hold an item anyone needs: with rivals at your level a
  match is close to a coin flip, so they hold only filler and traps from the
  multiworld (new option team_trials_filler_only, on by default; off: anything,
  like before). Important items that no longer fit go to your starting inventory.

## 0.16.0
Item changes for new seeds: regenerate to get them. Needs the matching server.
- Support cards are SSR Tickets now: "SSR Ticket (Speed)", "(Wit)", etc. instead
  of one item per card. Each ticket gives a card of its type that you don't have
  yet, and the cards that are good in the scenarios are more likely, so less
  trash. The seed decides which card each ticket gives, so logic still knows
  your cards and you always get the same ones (reconnect, async, reinstall).
- Rainbow Uncap Crystals stay their own items: limit break whichever card you
  want.
- New option `duplicate_supports` (off by default): a ticket can give a card you
  already have, and the copy limit-breaks it like in the game, so you weigh a
  weaker card with more limit breaks against a better one at limit break 0.
- High ranks also need the right deck in logic: rank S and up asks for Speed and
  Wit cards and enough trainees (S: 2 Speed, 2 Wit, 8 trainees; SS: 3, 3, 12;
  UG: 4, 4, 16; never more than the seed has). The tracker follows it.
- Legend Race ladder rivals are tougher from rung A up: stronger stats (up to the
  1200 cap), Great mood like you, white skills turned gold and a stronger unique
  skill, and a field that keeps up instead of filler. The C-B+ rungs are as before.
- Legend Race rivals ask for a usable uma in logic, not just a score: from rung A,
  SSR cards (each brings a gold skill), Progressive Starting Skill Points and
  Trainee Awakenings, plus Stamina cards for the long ones (A: 4 cards, 1 SP item;
  S: 6 cards, 1 Stamina, 2 SP, 2 awakenings; SS+ 3000 m: 6, 3, 3, 5). Starting
  Skill Points and Trainee Awakening are progression items now.

Server fixes (these work with older seeds too):
- Team Trials: the race no longer hangs after Race. The automatic team put
  every uma in sprint and mile, leaving the other distances empty; it now fills
  one runner per distance first, by distance and ground aptitude. A match stuck
  that way is dropped on the next visit (needs 5 umas).
- Team Trials: generated rival teams race for real. They were fielded at random
  distances and styles (G aptitude in sprint or dirt) and, against a young team,
  with every stat at 1, so they came last every time and every match ended the
  same. Now each runs where she has B or better, in her best style, with stats
  that match your team's strength.
- Unity Cup: Spirit Burst skill hints (Ignited Spirit and the rest) show up in
  the skill list. They were granted onto a copy of the trainee the server threw
  away after training, so only the result card showed them.
- Trackblazer (MANT): buying in the shop works. The game calls
  single_mode_free/multi_item_exchange_2 and the server only knew another
  spelling, so the purchase got an empty "OK" and nothing happened. The banner
  link and Live Theater performer presets had the same misspelling, fixed too.
- Resting: "Sleep Deprived" (the +30 energy rest) no longer gives Slow
  Metabolism; like the real game, it can only give Night Owl.
- Unity Cup: the finals no longer black-screen when Team Zenith powers up. The
  cutscene needs Bitter Glasse and Little Cocon on the team, and the server had
  swapped them for mob runners. Careers waiting at the finals get the fixed
  team on their next load.

## 0.15.1
Server fixes.
- Team Trials: no more "team not found" when you never formed a team; your best
  umas race until you set one.
- Unity Cup: the team always has 10 members (training or bringing one of the
  scenario's own characters, or a pal card, left it at 9 and locked out the
  first Unity Cup). Careers already at 9 are filled on their next load.
- Unity Cup: a purple flame is 0% failure again (failure rates were read from
  before the turn's bursts, so they and the flames didn't match).
- Pal and group cards: Riko's middle choice unlocks her dates and ending her
  chain sticks; Heirs to the Throne / Team Sirius members get one date each
  (no more endless recreation with random events), and running out of Pure
  Passion no longer plays a random event.

## 0.15.0
Logic changes for new seeds: regenerate to get them. Needs the matching server.
- Support cards aren't all worth the same anymore: each SSR is rated per
  scenario (60-130% of an average SSR, loose on purpose) with Tachyon's Lab's
  tier list model (every stat weighted alike, as rank score counts them), and
  logic counts your best 6 (an average card is still 1200). With up to 6 cards
  logic is about where it was; with more, your best ones carry it, up to 1560 a
  card. Light Hello is set by hand: strong in Grand Live only.
- Scenario rank checks use that scenario's ratings (Tazuna only helps in URA, Riko
  only in Unity); other checks use your best scenario.
- A scenario's link cards (Unity: Rice Shower, Taiki, Fukukitaru, Urara...; Grand
  Live: Suzuka, Bourbon, Tachyon, Falcon) count 20% more in that scenario.
- Web panel tracker: rates the cards too (seeds before 0.15.0 keep every card
  average).
- Fix: Team Trials works every time.
- Scout lists a single banner (the newest paid-carat daily single) instead of
  every banner; pulls stay off on the Archipelago save.

## 0.14.2
- Web panel, Archipelago page: new **Game setup** section. It checks `hachimi/`,
  both plugins, `config.json` and `master.mdb`. **Fix** installs this release's
  `umapd_archipelago.dll` and lists both plugins in `config.json` (backed up to
  `config.json.bak`). The server packages now include the DLL.
- `umapd_archipelago.dll` builds reproducibly (Zig 0.17.0, no debug info): the
  same source gives the same SHA256.

## 0.14.1
- Launcher: when the game folder has no `master.mdb`, it asks you to pick it (a
  file dialog) and remembers it. With more than one copy it uses the newest, and
  it warns when the one it uses is over 14 days old. `--mdb <path>` picks another.
- With `master.mdb` outside the game folder, the server still finds `hachimi/`,
  so the plugin rereads the Legend Race dates.

## 0.14.0
Logic changes for new seeds: regenerate to get them.
- Logic expects much weaker careers without supports (a base-deck career is
  ~8.5k): base 7500 / 8500 / 9500 (relaxed / normal / expert), 300 per training
  item, 1200 per maxed SSR (half until 4 crystals can max it). A 20000 goal
  needs about 3 maxed SSRs on normal, so cards can no longer sit behind ranks
  you can't reach without them.
- Rank checks within 500 of a `rank_score` goal aren't generated (UG 19600 for
  a 20000 goal came with the win). With `legend_race`, the SS+ rival is the goal,
  not a check.
- Checks and goals past what every buff could reach (weak settings: few SSRs,
  no crystals) only ask for every buff instead of failing generation.
- Web panel tracker: Team Trials checks show whether they are in logic.

## 0.13.1
- Fix: when a seed has fewer checks than items, training and starting stats are
  now the last items moved to start inventory, so the goal is no longer in
  logic before any check (crystals, supports and trainees go first).

## 0.13.0
- The server is in this repo now: `server/` is UmamusumePS (AGPL-3.0, by
  systemless10) with Archipelago support. The world moved to `apworld/`.
- Every account on the server plays Archipelago; a new seed starts the save over.
- Legend Race ladder works on the new server (C..SS+, `legend_race` goal too).
- Web panel is Archipelago only, with a Download logs button for bug reports.
- Server packages for Linux and Windows with the race engines prebuilt (no Rust
  needed, Python 3.11+).
- `umapd_archipelago.dll` is required now: put it in `<game>/hachimi/` next to
  `hachimi_redirect.dll` ([setup](docs/setup.md#2-point-the-game-at-the-server)).
- `apworld/umamusume/tables.py` is the source of truth for ids; the server
  mirrors it.

## 0.12.0
Needs the matching server.
- The release now also has `umapd_archipelago.dll`, the optional Hachimi Edge
  plugin (live sync), prebuilt from `source_code_dll/`.
- Support cards arrive at limit break 0 instead of maxed. New item: Rainbow Uncap
  Crystal, one limit break for any SSR you pick (4 max a card). `uncap_crystals`
  (default 24, a deck of 6) are always in the pool; spare checks add up to half as
  many more at random.
- The Archipelago save has Support Pt and Monies to the game's cap, so leveling
  cards is free: the cards and crystals are the loot.
- `maxed_supports: true` keeps the old maxed cards (no crystals). Seeds from
  0.11.0 and older keep maxed cards too.
- Logic: a card counts half, the other half once 4 crystals can max it.
- Default seed: 51 cards, ~31 crystals, ~25 filler.

## 0.11.0
Needs the matching server.
- Any set of checks generates: items that don't fit are start inventory (most
  wanted stay in the pool: scenarios, trainees, cards, Progressive Training...).
  Everything off is a 24-check game that starts with the rest.
- `support_count` is a floor: half the spare checks deal more SSR cards, still
  even by stat (67 cards and 37 filler with the defaults, every SSR with
  everything on).
- `starting_scenario`: unity_cup, grand_live and trackblazer too.
- items-and-checks.md: what a seed holds with checks turned on and off.

## 0.10.1
- Check groups for `exclude_locations` / `priority_locations`: `Team Trials`,
  `G1`, `Fans`, `Legend Race`... (`exclude_locations: [Team Trials]` keeps the
  Team Trials checks but only filler and traps land there).

## 0.10.0
Needs the matching server.
- Team Trials checks hold multiworld items like any other check (50 more checks
  in the pool by default). `team_trials_roulette: true` brings back the old
  roulette of your own filler and traps (`team_trials_trap_percentage`).
- Trainee Awakening: one per trainee the seed gives you by default
  (`trainee_awakenings: one_per_trainee`, 20 with the defaults; was 3). One that
  arrives with every trainee maxed waits for the next trainee you claim.
- SSR support cards are dealt evenly by stat: 30 = 6 each of Speed, Stamina,
  Power, Guts and Wit (Friend/Group cards only past 100).
- Minor Starting Skill Points is rarer in the filler (weight 10, was 25).
- items-and-checks.md opens with the loot table: what a default seed holds, how
  many of each and what they do.
- The seed records its apworld version; the server warns when it
  doesn't match.

## 0.9.0
Needs the matching server.
- Team Trials checks are per race won (each of a match's 5, lost match or not),
  not per match: "Team Trials: win N races". Default 50 (was 10), up to 100.
- They hold your own filler now, `team_trials_trap_percentage` of it traps
  (default 25: 38 good, 12 traps of 50), instead of other players' items.
- Traps and boons stay queued until a career reaches its final (any place): a
  career given up or lost before it hands them back. Repeats of the same one wait
  for the next career instead of being used up together.
- Dream's Luck is no longer an item (too strong; it stays a separate server mod,
  off on the Archipelago save).
- Legend Race ladder: 10 rivals, C, C+, B, B+, A, A+, S, S+, SS, SS+ (was 5),
  each its own boss and course.
- Fan checks every 250k up to 3M (12, was 5).
- `g1_per_scenario` (off by default): win each G1 in each scenario, 136 more checks.
- Different races checks every 5 wins (5, 10 ... 75: 15 checks, was 5).
- `support_count` default 30 (was 20): more SSR cards, less filler.
- Team Trials RP on the Archipelago save: the 5-RP bar refills in 30 min (was
  10 h), halved per Progressive RP Recovery (15, 7.5, ~4 min).
- Tunnel Vision Trap's text: it turns off one stat's Progressive Training bonus;
  the training still gives its normal points.
- Tracker: each G1 shows its course, which of your trainees has it as a
  goal race (and which shuffled ones don't belong to you yet), and who has A
  aptitude for it; hinted checks show it too.

## 0.8.0
Needs the matching server.
- "Finish a <scenario> career" now needs the scenario's final won (1st in the
  turn-78 race). The trainee checks still only need the last turn.
- `g1_place` (1-3, default 1): a G1 check counts at that place or better.

## 0.7.1
- Logic counts SSR support cards: +300 to the estimate per card, up to 6 (a deck).
  They're progression items now. Ranks and goals come into logic sooner, closer
  to how fast a real player gets there.

## 0.7.0
Needs the matching server.
- `starting_scenario: shuffled`: start with a random scenario; the others (URA
  included, now an item) are found in the multiworld.
- `starting_trainee_count` (1-10, default 5) random starting trainees.
- `starting_supports` (0-10): random SSR support cards from the start, maxed.
- Trainee Awakening item (`trainee_awakenings`, default 3): a random trainee you
  own goes to 5 stars and potential level 5.
- `fan_checks` (on): reach 250k, 500k, 1M, 2M and 3M fans over your careers.
- New goal `legend_race`: beat the SS+ Legend Race rival.
- `trap_weights`: how often each trap shows up (0 = never).

## 0.6.2
- Team Trials is a support roulette: each win sends another player one of their
  useful items, filler or traps (never progression). Played alone, it holds your
  own non-progression items. Traps can land anywhere again.
- `team_trials_checks` goes up to 30 (default 10). Logic stops asking for more
  past the 10th win.

## 0.6.1
- Team Trials checks only ever hold filler or traps (from any game). (Replaced in 0.6.2.)
- A scenario's rank check is only generated if logic can reach it: on `relaxed`,
  URA Finale: rank UG needs 19600 but URA tops out at 19250 with every item, so
  it's gone there (it made the seed fail its accessibility check).

## 0.6.0
- Legend Race rival ladder (`legend_ladder`, on by default): beat the B, A, S,
  SS and SS+ rivals in turn, 5 checks. The Archipelago save always sees its
  current rival and its entries cost no ticket, so it can't get stuck.

## 0.5.0
- New goal `all_scenarios`: finish a career in each of the 4 scenarios.
- With the `rank_score` goal, rank checks above the goal score are not generated,
  so no item ever sits past the goal (UG2/UG3 are gone at the default 20000).
- `starting_trainees: shuffled` (default): the Archipelago save starts with 5
  random trainees instead of a new account's usual five (`default`). The value
  is not called `random`: in a yaml that word picks an option at random.

## 0.4.0
- Filler is now small permanent buffs and boons: Minor Starting Stats (+5 all),
  Minor Starting Skill Points (+50), Pep Talk, Lucky Charm and RP Refill (with
  Team Trials checks). The mail filler (Monies, clocks, crystals...) is gone.
- SSR support cards from the multiworld arrive maxed when claimed.

## 0.3.0
- Team Trials checks: win your 1st..Nth match (`team_trials_checks`, 0-10).
- Progressive RP Recovery (up to 3): Team Trials RP refills twice as fast each.
- Each seed has its own save; going back to a seed resumes it.

## 0.2.1
- `logic_base` in slot data, for the server's built-in tracker.

## 0.2.0
- First release: 34 G1 checks, scenario finishes and rank tiers, global rank
  ladder, unique-race milestones, trainee careers; scenarios, per-stat training,
  starting stats/SP, stat caps, Training Guard, Dream's Luck, trainees and SSR
  supports as items; next-career traps; goals `rank_score` and `g1_collector`.
