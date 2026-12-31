/** What an AI session does, in plain words. The logs keep the exact action and outcome codes; somebody who
 * watches wants "Fighting a wolf", not `attack ref=FF000F5C style=tactical`. Unknown codes are still shown,
 * with their underscores removed. */

export function capital(text) {
  const s = String(text ?? "").trim();
  return s ? s[0].toUpperCase() + s.slice(1) : "";
}

export function plain(code) {
  return capital(String(code ?? "").replaceAll("_", " "));
}

const THINGS = new Set(["DOOR", "CONT", "ACTI", "FURN", "FLOR", "TREE", "STAT", "MISC", "WEAP", "ARMO", "CLOT", "BOOK",
  "INGR", "ALCH", "KEYM", "LIGH", "AMMO", "APPA", "SGST", "SLGM"]);

/** Creatures and nameless spawns read "a wolf"; people with a name of their own keep it. */
function named(target) {
  const name = target?.name;
  if (!name) return "";
  if (target.type === "CREA" || (target.type === "NPC_" && /^FF/i.test(target.ref || ""))) {
    const lower = name.toLowerCase();
    return `${/^[aeiou]/.test(lower) ? "an" : "a"} ${lower}`;
  }
  if (!THINGS.has(target.type) || /^(a|an) /i.test(name)) return name;
  return /^the /i.test(name) ? name.replace(/^The /, "the ") : `the ${name}`;
}

/** Where a door or a way leads. The game calls its open world Tamriel. */
function place(target) {
  const to = target?.leads_to;
  return to && to !== "Tamriel" ? to : "";
}

/** "path to Wood Door to Broken Promises Cave" is about the cave. */
function sought(query) {
  const text = String(query || "").replace(/^(the )?(path|route|way) to /i, "");
  return text.replace(/^.*?\b(door|gate|portal|trapdoor)s? to /i, "") || text;
}

const DIRECTIONS = { forward: "forward", back: "back", left: "left", right: "right" };
const TOPICS = {
  inventory: "the inventory", alchemy: "the potion recipes", goals: "the goals", destinations: "the known places",
  equipment: "the equipment", spells: "the spells", trade: "what to trade", opportunities: "what there is to do",
  supplies: "the supplies", attributes: "the attributes", skills: "the skills", completed: "the finished quests",
};
const KEYS = {
  tab: ["Using the menu key", "Use the menu key"], inventory: ["Opening the inventory", "Open the inventory"],
  map: ["Opening the map", "Open the map"], magic: ["Opening the spells", "Open the spells"],
  wait_menu: ["Opening the wait menu", "Open the wait menu"], cast: ["Casting a spell", "Cast a spell"],
  sneak: ["Sneaking", "Sneak"], jump: ["Jumping", "Jump"], ready: ["Drawing the weapon", "Draw or put away the weapon"],
  pov: ["Changing the view", "Change the view"],
};

const ACTIONS = {
  go_to: (a, t) => {
    const who = named(t) || (a.marker != null ? "the marked place" : "a chosen spot");
    return [`Walking to ${who}`, `Walk to ${who}`];
  },
  travel: (a, t) => {
    const beyond = sought(t?.name); // "Door to The Gold Coast"
    const where = place(t) || (beyond !== t?.name ? beyond : "") || named(t) || (a.query ? sought(a.query) : "the chosen place");
    return [`Travelling to ${where}`, `Travel to ${where}`];
  },
  fast_travel: (a) => [`Fast travelling to ${a.query || "a known place"}`, `Fast travel to ${a.query || "a known place"}`],
  activate: (a, t) => {
    if (!t) return ["Using what is ahead", "Use what is ahead"];
    if (t.leads_to) {
      const to = place(t);
      return to ? [`Going through the door to ${to}`, `Go through the door to ${to}`] : ["Going outside", "Go outside"];
    }
    const who = named(t);
    if (t.type === "NPC_" || t.type === "CREA") return t.dead ? [`Searching ${who}`, `Search ${who}`] : [`Talking to ${who}`, `Talk to ${who}`];
    if (t.type === "DOOR" || t.type === "CONT") return [`Opening ${who}`, `Open ${who}`];
    if (t.type === "ACTI" || t.type === "FURN") return [`Using ${who}`, `Use ${who}`];
    return [`Taking ${who}`, `Take ${who}`];
  },
  attack: (a, t) => [`Fighting ${named(t) || "an enemy"}`, `Fight ${named(t) || "an enemy"}`],
  spar: (a, t) => [`Sparring with ${named(t) || (a.ref ? "an enemy" : "a summoned creature")}`, `Spar with ${named(t) || (a.ref ? "an enemy" : "a summoned creature")}`],
  retreat: (a, t) => (t && t.type !== "DOOR" ? [`Retreating from ${named(t)}`, `Retreat from ${named(t)}`] : ["Retreating", "Retreat"]),
  evade: () => ["Taking cover", "Take cover"],
  protect: () => ["Casting a shield spell", "Cast a shield spell"],
  heal: () => ["Healing", "Heal"],
  recover_magicka: () => ["Resting to regain magicka", "Rest to regain magicka"],
  practice: () => ["Practicing spells", "Practice spells"],
  repair: () => ["Repairing gear", "Repair gear"],
  brew: (a) => (a.query ? [`Brewing ${a.query} potions`, `Brew ${a.query} potions`] : ["Brewing potions", "Brew potions"]),
  gather: () => ["Gathering ingredients", "Gather ingredients"],
  loot: (a, t) => (t ? [`Searching ${named(t)}`, `Search ${named(t)}`] : ["Searching for loot", "Search for loot"]),
  stash: (a) => (a.direction === "withdraw" ? ["Taking items out of storage", "Take items out of storage"]
    : a.direction === "test" ? ["Testing a container for storage", "Test a container for storage"] : ["Storing items", "Store items"]),
  sell: () => ["Selling items", "Sell items"],
  buy: () => ["Buying items", "Buy items"],
  drop: (a, t) => [`Dropping ${t?.name || "an item"}`, `Drop ${t?.name || "an item"}`],
  ask: (a, t) => [`Talking to ${named(t) || "somebody"}`, `Talk to ${named(t) || "somebody"}`],
  charm: (a, t) => [`Charming ${named(t) || "somebody"}`, `Charm ${named(t) || "somebody"}`],
  yield: (a, t) => [`Making peace with ${named(t) || "a friend"}`, `Make peace with ${named(t) || "a friend"}`],
  follow: (a, t) => [`Following ${named(t) || "somebody"}`, `Follow ${named(t) || "somebody"}`],
  listen: () => ["Listening", "Listen"],
  sit: () => ["Sitting down", "Sit down"],
  survey: (a) => {
    const what = a.query ? sought(a.query) : "";
    if (!what) return ["Looking for places to go", "Look for places to go"];
    return /^(the )?(path|route|way) to /i.test(a.query) ? [`Finding the way to ${what}`, `Find the way to ${what}`] : [`Looking for ${what}`, `Look for ${what}`];
  },
  consult: (a) => {
    if (a.topic === "guide") return a.query ? [`Reading the guide: ${a.query}`, `Read the guide: ${a.query}`] : ["Reading the guide", "Read the guide"];
    if (a.topic === "journal") return a.query ? [`Checking the journal: ${a.query}`, `Check the journal: ${a.query}`] : ["Checking the journal", "Check the journal"];
    const what = TOPICS[a.topic] || String(a.topic || "its notes").replaceAll("_", " ");
    return [`Checking ${what}${a.query ? `: ${a.query}` : ""}`, `Check ${what}${a.query ? `: ${a.query}` : ""}`];
  },
  menu_select: (a, t) => (t?.name ? [`Choosing “${t.name}”`, `Choose “${t.name}”`] : ["Choosing in the menu", "Choose in the menu"]),
  set_hours: (a) => [`Setting the wait to ${a.hours} hours`, `Set the wait to ${a.hours} hours`],
  set_quantity: (a) => [`Setting the amount to ${a.count}`, `Set the amount to ${a.count}`],
  bind_hotkey: (a, t) => [`Putting ${t?.name || "an item"} on key ${a.slot}`, `Put ${t?.name || "an item"} on key ${a.slot}`],
  name_character: (a) => [`Naming the character ${a.name || ""}`, `Name the character ${a.name || ""}`],
  press: (a) => KEYS[a.key] || [`Pressing ${plain(a.key).toLowerCase()}`, `Press ${plain(a.key).toLowerCase()}`],
  move: (a) => [`Walking ${DIRECTIONS[a.dir] || "on"}`, `Walk ${DIRECTIONS[a.dir] || "on"}`],
  look: () => ["Looking around", "Look around"],
  inspect: () => ["Taking a closer look", "Take a closer look"],
  wait: () => ["Waiting a moment", "Wait a moment"],
  wait_hour: (a) => (a.until ? [`Waiting until ${a.until} o'clock`, `Wait until ${a.until} o'clock`] : ["Waiting an hour", "Wait an hour"]),
  rejoin_path: () => ["Getting back on the path", "Get back on the path"],
  snap_pathgrid: () => ["Getting back on the path", "Get back on the path"],
  surface: () => ["Swimming up for air", "Swim up for air"],
  plan: (a) => (Array.isArray(a.goals) && !a.goals.length ? ["Clearing the goals", "Clear the goals"] : ["Setting goals", "Set goals"]),
  console: () => ["Running a console command", "Run a console command"],
  done: () => ["Reporting the goal as done", "Report the goal as done"],
  give_up: () => ["Giving up", "Give up"],
  // Zero-pause 60 Hz rt-play intents
  roam_heading: (a) => {
    const yaw = Number(a.rel_yaw_deg ?? 0);
    if (Math.abs(yaw) > 120) return ["Turning back to explore", "Turn back to explore"];
    if (yaw < -15) return ["Veering left to explore", "Veer left to explore"];
    if (yaw > 15) return ["Veering right to explore", "Veer right to explore"];
    return ["Exploring straight ahead", "Explore straight ahead"];
  },
  approach_interact: (a, t) => {
    const who = a.label || named(t) || a.ref || "a nearby object";
    const ft = Number(a.form_type ?? 0);
    if (ft === 24) return [`Going through door ${who}`, `Open door ${who}`];
    if (ft === 18) return [`Pulling switch ${who}`, `Use switch ${who}`];
    if (ft === 35) return [`Walking up to ${who}`, `Talk to or search ${who}`];
    if (ft === 23) return [`Approaching ${who} to search`, `Search ${who}`];
    if (ft === 21) return [`Reading ${who}`, `Read ${who}`];
    return [`Approaching ${who}`, `Interact with ${who}`];
  },
  activate_now: (a, t) => {
    const who = a.label || named(t) || a.ref || "what is ahead";
    return [`Activating ${who}`, `Activate ${who}`];
  },
  combat_engage: (a, t) => {
    const foe = a.label || named(t) || "an enemy";
    return [`Fighting ${foe}`, `Fight ${foe}`];
  },
  combat_kite: (a, t) => {
    const foe = a.label || named(t) || "nearby enemies";
    return [`Kiting back from ${foe}`, `Kite away from ${foe}`];
  },
  cast_heal: () => ["Casting a healing spell", "Cast a healing spell"],
  menu_click: (a, t) => {
    const lbl = a.label || t?.name;
    return lbl ? [`Choosing “${lbl}”`, `Choose “${lbl}”`] : ["Choosing in the menu", "Choose in the menu"];
  },
  close_menu: () => ["Closing the menu", "Close the menu"],
  dialogue_advance: () => ["Advancing spoken dialogue", "Advance spoken dialogue"],
  type_text: (a) => [`Typing “${a.text || ""}”`, `Type “${a.text || ""}”`],
  tap_hotkey: (a) => {
    const tag = String(a.menu_tag || "");
    if (tag.startsWith("inv")) return ["Opening the inventory", "Open the inventory"];
    if (tag.startsWith("map")) return ["Opening the map & journal", "Open the map & journal"];
    if (tag.startsWith("magic")) return ["Opening the magic menu", "Open the magic menu"];
    return ["Pressing a menu hotkey", "Press a menu hotkey"];
  },
  idle_wait: () => ["Waiting for transition", "Wait for transition"],
  blackboard_update: (a) => [`Updating errand: ${a.errand || "new focus"}`, `Update errand: ${a.errand || "new focus"}`],
};

/** `now` for the turn being played, `turn` for the list of turns. */
export function actionWords(action, target) {
  if (typeof action === "string") action = { type: action };
  const kind = action?.type || action?.intent;
  if (!kind) return { now: "", turn: "" };
  // Own keys only: an action type comes from a file, and "constructor" is not a wording.
  const words = Object.hasOwn(ACTIONS, kind) ? ACTIONS[kind](action, target || null) : null;
  if (words) return { now: words[0].trim(), turn: words[1].trim() };
  const text = plain(kind) + (target?.name ? `: ${target.name}` : "");
  return { now: text, turn: text };
}

/** The exact action, as logged. */
export function actionCode(a) {
  if (!a || typeof a !== "object") return typeof a === "string" ? a : "";
  const kind = a.type || a.intent || "";
  const extra = Object.entries(a)
    .filter(([k]) => k !== "type" && k !== "intent" && k !== "summary")
    .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`);
  return [kind, ...extra].filter(Boolean).join(" ");
}

const OUTCOMES = {
  arrived: ["Arrived", "ok"], travelled: ["Arrived", "ok"], at_door: ["At the door", "ok"], already_here: ["Already there", ""],
  arrived_no_target: ["Arrived, but it is not in view", "warn"], cell_changed: ["Went through", "ok"],
  killed: ["Killed it", "ok"], retreated: ["Got away", "ok"], followed: ["Kept up", "ok"],
  done: ["Done", "ok"], complete: ["Done", "ok"], completed: ["Done", ""], ran: ["Done", ""], set: ["Set", ""], planned: ["Goals set", "ok"],
  gained: ["Skill went up", "ok"], level_earned: ["Ready to level up", "ok"], level_full: ["No more gains this level", ""], no_gain: ["No skill gain", ""],
  restored: ["Restored", "ok"], mp_full: ["Magicka is full", "ok"], partial: ["Partly done", ""], waited: ["Waited", "ok"], surfaced: ["Reached air", "ok"],
  deposited: ["Stored", "ok"], withdrawn: ["Taken out", "ok"], trusted: ["Safe to store in", "ok"],
  clicked: ["Chosen", ""], scrolled: ["Scrolled", ""], toggled: ["Switched", ""], location_clicked: ["Place chosen", ""], view: ["Looked", ""], looked: ["Looked", ""],
  read: ["Read", ""], searched: ["Searched", ""], already_searched: ["Searched before", ""], quiet: ["Nobody spoke", ""],
  menu_opened: ["A menu opened", ""], menu_closed: ["Menu closed", ""], choice: ["Was asked to choose", ""], greeting_only: ["Only a greeting", ""], closed: ["The talk ended", ""],
  target_changed: ["Something came into view", ""], stationary: ["They stood still", ""], node_on_other_floor: ["The path is on another floor", "warn"],
  hostile_near: ["Stopped, enemy near", "warn"], second_foe: ["Stopped, second enemy", "warn"], enemies_near: ["Stopped, enemies near", "warn"], people_near: ["Stopped, people near", "warn"],
  hazard_near: ["Stopped, danger ahead", "warn"], danger: ["Still in danger", "warn"], interrupted: ["Interrupted", "warn"],
  hp_drop: ["Lost health", "bad"], hp_low: ["Health is low", "bad"], health_low: ["Health is low", "bad"], low_breath: ["Low on breath", "bad"], fell: ["Fell", "bad"],
  low_magicka: ["Not enough magicka", "warn"], unsafe: ["Not safe here", "warn"], wait_blocked: ["Waiting is not allowed here", "warn"],
  timeout: ["Ran out of time", "warn"], stuck: ["Got stuck", "warn"], blocked: ["Blocked", "warn"], same_blocked_route: ["Same way, still blocked", "warn"],
  unreachable: ["Could not reach it", "warn"], wrong_floor: ["Wrong floor", "warn"], locked_door: ["Locked door", "warn"], door_stuck: ["The door did not open", "warn"],
  refused: ["Not possible", "warn"], refused_by_game: ["The game said no", "warn"], unavailable: ["Not available", "warn"], no_effect: ["No effect", "warn"], no_change: ["Nothing changed", "warn"],
  unconfirmed: ["Not confirmed", "warn"], travel_unconfirmed: ["Travel not confirmed", "warn"], cast_unconfirmed: ["Cast not confirmed", "warn"],
  no_match: ["Nothing found", "warn"], not_in_saved_log: ["Not in the journal", "warn"], nothing_here: ["Nothing here", ""], none_left: ["None left", ""], no_plants: ["No plants here", ""],
  no_batch: ["Nothing to brew", ""], nothing_to_sell: ["Nothing to sell", ""],
  lightened: ["Dropped spare weight", ""], still_over_encumbered: ["Still too heavy", "warn"], not_over_encumbered: ["Not too heavy", ""], not_enough: ["Nothing left to drop", "warn"], mixture_failed: ["The mix failed", "warn"], no_eligible_gear: ["Nothing to repair", ""], no_hammers: ["No repair hammers", "warn"], hammers_depleted: ["Out of repair hammers", "warn"],
  lost: ["Lost sight of them", "warn"], foe_gone: ["The enemy is gone", ""], foe_keeps_away: ["The enemy keeps away", "warn"], kited_away: ["The enemy keeps away", "warn"],
  target_given_up: ["Gave up on it", "warn"], give_up: ["Gave up", "warn"], cast_limit: ["Enough casts for now", ""], pending_checkpoint: ["Needs a new save first", ""],
};
const BY_ACTION = {
  go_to: { timeout: ["Still on the way", ""] }, travel: { timeout: ["Still on the way", ""] },
  attack: { timeout: ["Still fighting", "warn"] }, spar: { timeout: ["Still sparring", ""] },
  drop: { clicked: ["Dropped", ""] }, loot: { done: ["Searched", "ok"] }, consult: { searched: ["Read", ""] },
  heal: { restored: ["Healed", "ok"] }, wait_hour: { restored: ["Magicka restored", "ok"] }, recover_magicka: { restored: ["Magicka restored", "ok"] },
};

/** { text, tone }: tone is "ok", "warn", "bad" or "" (neither good nor bad). */
export function outcomeWords(outcome, action, target) {
  if (!outcome) return { text: "", tone: "" };
  const type = typeof action === "string" ? action : (action?.type || action?.intent);
  if (outcome === "cell_changed" && target?.leads_to === "Tamriel") return { text: "Outside", tone: "ok" };
  const special = Object.hasOwn(BY_ACTION, type) && Object.hasOwn(BY_ACTION[type], outcome) ? BY_ACTION[type][outcome] : null;
  const found = special || (Object.hasOwn(OUTCOMES, outcome) ? OUTCOMES[outcome] : null);
  // Some answers are whole sentences for the model. Show them as they are.
  return found ? { text: found[0], tone: found[1] } : { text: plain(outcome), tone: "" };
}

/** The model's note is mostly what it expects of the turn. */
export function noteWords(note) {
  const text = String(note || "").trim();
  if (!text) return null;
  const rest = text.replace(/^(i )?expect(ing|s)?( that)?\s+/i, "");
  if (rest !== text) return { label: "Expects", text: rest };
  return /\b(should|will|unless|expect)\b/i.test(text) ? { label: "Expects:", text } : { label: "Note:", text };
}

/** Before the first look of a run only the place of its save is known. */
export function placeWords(location) {
  return String(location || "").replace(/^Last save · /, "Last saved in ");
}

/** How a finished run went. */
export const RESULTS = {
  goal_met: ["Goal met", "ok"], progressed: ["Progressed", "ok"], died: ["Died", "bad"], stalled: ["Got stuck", "warn"],
  no_progress: ["No progress", ""], error: ["Error", "bad"], lost: ["Lost", "bad"],
};
export const VERDICTS = {
  passed: ["Passed", "ok"],
  failed: ["Not reached", ""],
  refused: ["Refused", "warn"],
  unverified: ["Not verified", "warn"],
  clean_soak: ["Clean soak", "ok"],
  incident_found: ["Issue caught", "warn"],
  harness_error: ["Did not run", "bad"],
};

export function resultWords(session) {
  const known = (map, key) => (Object.hasOwn(map, key ?? "") ? map[key] : null);
  const found = known(RESULTS, session.outcome) || (session.state === "lost" ? RESULTS.lost : null) || known(VERDICTS, session.verdict);
  return found ? { text: found[0], tone: found[1] } : { text: plain(session.outcome || session.verdict || session.state || "Ended"), tone: "" };
}

const STOPS = {
  done: "The AI reported it was done", complete: "The goal was complete", stopped: "It was told to stop", operator_stopped: "It was told to stop",
  dead: "The character died", give_up: "The AI gave up",
  stalled: "It made no progress", error: "An error", max_turns: "The limit of turns", max_decisions: "The limit of decisions",
  wall_limit: "The time limit", max_active_ms: "The limit of game time",
  driver_invalid: "The model's answers could not be used", driver_timeout: "The model did not answer in time", obs_timeout: "The game did not answer in time",
  game_exited: "The game closed", exited: "The game closed", shim_missing: "The game capture was missing",
  ended_by_tool: "Ended by a tool",
  game_crashed: "The game crashed", main_freeze: "The main thread froze", render_hang: "The Vulkan renderer hung",
  loading_hang: "Stuck on a loading screen", fade_hang: "Stuck on a screen fade",
  rt_shm_timeout: "Real-time telemetry did not connect in time", game_exited_on_boot: "The game closed during startup",
};
export const stopWords = (reason) => (Object.hasOwn(STOPS, reason ?? "") ? STOPS[reason] : plain(reason));

/** The headline repeats the result: keep only what the run did. */
export function didWords(headline) {
  const parts = String(headline || "").split(" · ");
  if (parts.length > 1 && /^(Progressed|No progress|Goal met|Error|Died|Clean 60 Hz soak)$/.test(parts[0])) parts.shift();
  return parts.join(", ");
}
