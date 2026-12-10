extends Node
## Gameplay numbers, ported from the Unreal C++ (cm -> m). Sources:
## unreal/Source/CedarLodge/CedarGameData.cpp (removed 2026-12-10; in git history up to b689730),, CedarTypes.h, CedarCharacter.cpp, CedarTDMGameMode.cpp.

enum Weapon { RIFLE, PISTOL, SNIPER, KNIFE }
enum Stance { STAND, CROUCH, PRONE }
enum Difficulty { EASY, NORMAL, HARD, VERY_HARD }

# Physics layers (bit values). Map boxes carry the web-version flags F_SOLID/F_BULLET/F_CAMERA/F_SEE.
const LAYER_SOLID := 1 << 0      # blocks movement
const LAYER_ACTORS := 1 << 1     # soldier bodies (movement)
const LAYER_HITBOX := 1 << 2     # soldier hit volumes (bullets)
const LAYER_BULLET := 1 << 3     # world geometry that stops bullets
const LAYER_CAMERA := 1 << 4     # world geometry the camera boom collides with
const LAYER_SIGHT := 1 << 5      # world geometry that blocks AI line of sight

# --- movement (CedarCharacter.cpp) ---
const WALK_SPEED := 5.2
const ADS_SPEED := 3.1
const CROUCH_SPEED := 2.6
const PRONE_SPEED := 0.6
const PRONE_TURN_DEG := 70.0
const JUMP_VELOCITY := 4.6
const GRAVITY := 9.8
const CAPSULE_RADIUS := 0.34
const STANCE_HALF_HEIGHT := { Stance.STAND: 0.88, Stance.CROUCH: 0.60, Stance.PRONE: 0.36 }
const STANCE_BOOM_Z := { Stance.STAND: 0.68, Stance.CROUCH: 0.42, Stance.PRONE: 0.20 }
const STANCE_SPEED := { Stance.STAND: WALK_SPEED, Stance.CROUCH: CROUCH_SPEED, Stance.PRONE: PRONE_SPEED }
const WALK_CYCLE_THRESHOLD := 3.2
const REF_WALK_SPEED := 2.6
const REF_JOG_SPEED := 4.6
const IDLE_SPEED := 0.25

# --- camera ---
const HIP_ARM := 2.8
const ADS_ARM := 1.55
const SHOULDER_OFFSET := 0.62
const HIP_FOV := 90.0
const CAMERA_BLEND := 12.0
const PITCH_MIN := -70.0
const PITCH_MAX := 50.0
const LOOK_DEG_PER_100PX := 9.0
const AIM_ASSIST_CONE_DEG := 4.0
const AIM_ASSIST_MIN_SCALE := 0.55
const AIM_ASSIST_RANGE := 45.0

# --- weapons (CedarGameData.cpp:27-34) ---
const HEADSHOT_MULT := 2.0
const WEAPONS := {
	Weapon.RIFLE:  { "name": "Rifle",  "dmg": 26.0, "range": 120.0, "falloff": 35.0, "min_frac": 0.7, "rpm": 720.0, "mag": 30, "reserve": 120, "reload": 2.2, "hip": 2.6, "ads": 0.6,  "ads_fov": 62.0, "recoil": 0.45, "auto": true,  "model": "m4" },
	Weapon.PISTOL: { "name": "Pistol", "dmg": 20.0, "range": 60.0,  "falloff": 18.0, "min_frac": 0.6, "rpm": 400.0, "mag": 12, "reserve": 48,  "reload": 1.4, "hip": 2.2, "ads": 0.9,  "ads_fov": 70.0, "recoil": 0.9,  "auto": false, "model": "m1911" },
	Weapon.SNIPER: { "name": "Sniper", "dmg": 95.0, "range": 250.0, "falloff": 150.0,"min_frac": 0.9, "rpm": 45.0,  "mag": 5,  "reserve": 20,  "reload": 3.0, "hip": 7.0, "ads": 0.05, "ads_fov": 22.0, "recoil": 4.0,  "auto": false, "model": "ksr29" },
	Weapon.KNIFE:  { "name": "Knife",  "dmg": 55.0, "range": 1.8,   "falloff": 1.8,  "min_frac": 1.0, "rpm": 100.0, "mag": 0,  "reserve": 0,   "reload": 0.0, "hip": 0.0, "ads": 0.0,  "ads_fov": 90.0, "recoil": 0.0,  "auto": false, "model": "sword" },
}
const CROUCH_HIP_SPREAD := 0.75
const PRONE_HIP_SPREAD := 0.45
const PRONE_ADS_SPREAD := 0.65
const PRONE_RECOIL := 0.60
const KNIFE_RADIUS := 0.30

# --- health (CedarTypes.h:85-94) ---
const MAX_HEALTH := 100.0
const REGEN_DELAY := 5.0
const REGEN_PER_S := 18.0

# --- team deathmatch (CedarTDMGameMode.cpp:23-37) ---
const TEAM_SIZE := 5
const KILLS_TO_WIN := 50
const MATCH_LENGTH := 600.0
const RESPAWN_DELAY := 3.5
const CORPSE_LIFE := 8.0
const SPAWN_REUSE_S := 4.0
const SPAWN_REUSE_PENALTY := 15.0
const SPAWN_JITTER := 5.0
const CONTACT_MEMORY := 12.0
const FEED_LIFE := 6.0
const BOT_ROLES := ["Assault", "Flanker", "Overwatch", "Support", "Assault"]

# --- bots (CedarGameData.cpp:59-65) ---
const DIFFICULTY := {
	Difficulty.EASY:      { "react": 0.75, "aim_err": 6.5, "sight": 55.0,  "fov": 80.0,  "hear": 25.0, "burst": 3, "pause": 1.10, "cover": 0.35, "flank": 0.15, "suppress": false, "retreat_hp": 20.0, "head_bias": 0.00, "settle": 1.2 },
	Difficulty.NORMAL:    { "react": 0.45, "aim_err": 3.8, "sight": 75.0,  "fov": 95.0,  "hear": 40.0, "burst": 5, "pause": 0.70, "cover": 0.65, "flank": 0.35, "suppress": true,  "retreat_hp": 35.0, "head_bias": 0.08, "settle": 0.8 },
	Difficulty.HARD:      { "react": 0.25, "aim_err": 2.0, "sight": 95.0,  "fov": 110.0, "hear": 55.0, "burst": 6, "pause": 0.45, "cover": 0.85, "flank": 0.55, "suppress": true,  "retreat_hp": 45.0, "head_bias": 0.18, "settle": 0.5 },
	Difficulty.VERY_HARD: { "react": 0.14, "aim_err": 1.0, "sight": 115.0, "fov": 125.0, "hear": 70.0, "burst": 7, "pause": 0.30, "cover": 0.95, "flank": 0.75, "suppress": true,  "retreat_hp": 55.0, "head_bias": 0.30, "settle": 0.3 },
}
const BOT_TURN_DEG_S := 540.0
const BOT_PERCEIVE_S := 0.2
const BOT_CLOSE_AWARENESS := 2.5
const BOT_FIRE_CONE_DEG := 6.0
const BOT_KNIFE_RANGE := 2.2
const BOT_PISTOL_RANGE := 15.0
const BOT_SNIPER_RANGE := 25.0

var difficulty: int = Difficulty.NORMAL


func weapon(id: int) -> Dictionary:
	return WEAPONS[id]


func bot_spec() -> Dictionary:
	return DIFFICULTY[difficulty]
