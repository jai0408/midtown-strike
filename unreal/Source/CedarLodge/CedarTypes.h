#pragma once

#include "CoreMinimal.h"
#include "CedarTypes.generated.h"

/** The two Team Deathmatch sides. The player is always on Alpha. */
UENUM(BlueprintType)
enum class ECedarTeam : uint8
{
	Alpha,
	Bravo,
	None
};

UENUM(BlueprintType)
enum class ECedarWeapon : uint8
{
	Rifle,
	Pistol,
	Sniper,
	Knife,
	Count UMETA(Hidden)
};

UENUM(BlueprintType)
enum class ECedarDifficulty : uint8
{
	Easy,
	Normal,
	Hard,
	VeryHard
};

UENUM(BlueprintType)
enum class ECedarStance : uint8
{
	Standing,
	Crouching,
	Prone
};

/** Static weapon tuning. Guns are hitscan; the knife is a short sphere sweep. */
struct FCedarWeaponSpec
{
	const TCHAR* Name = TEXT("");
	float Damage = 0.f;              // body damage per hit
	float HeadshotMultiplier = 2.f;
	float RangeCm = 0.f;             // max trace distance
	float FalloffStartCm = 0.f;      // damage starts dropping here...
	float FalloffMinFraction = 1.f;  // ...down to this fraction at RangeCm
	float FireIntervalS = 0.f;       // seconds between shots (or knife swings)
	int32 MagazineSize = 0;          // 0 = melee, no ammo
	int32 ReserveAmmo = 0;
	float ReloadS = 0.f;
	float HipSpreadDeg = 0.f;
	float AdsSpreadDeg = 0.f;
	float AdsFov = 90.f;             // camera field of view while aiming
	float RecoilPitchDeg = 0.f;
	bool bAutomatic = false;
};

/** Per-difficulty bot behaviour. Values tuned with Antigravity (see README "Gameplay"). */
struct FCedarDifficultySpec
{
	float ReactionS = 0.45f;         // delay before a bot reacts to a newly seen enemy
	float AimErrorDeg = 3.8f;        // starting aim error; shrinks while the bot keeps tracking a target
	float SightRangeCm = 7500.f;
	float SightHalfAngleDeg = 47.5f;
	float HearingRangeCm = 4000.f;
	int32 BurstRounds = 5;
	float BurstPauseS = 0.7f;
	float CoverChance = 0.65f;       // chance to seek cover when engaged
	float FlankChance = 0.35f;       // chance a squad member is sent to flank
	bool bSuppress = true;           // fire at the last known position after losing sight
	float RetreatHealth = 35.f;      // health below which the bot breaks contact to regenerate
	float HeadshotBias = 0.08f;      // fraction of aimed shots that target the head
	float AimSettleS = 0.6f;         // time for aim error to shrink to a third while tracking
};

namespace CedarGame
{
	CEDARLODGE_API const FCedarWeaponSpec& GetWeaponSpec(ECedarWeapon Weapon);
	CEDARLODGE_API const FCedarDifficultySpec& GetDifficultySpec(ECedarDifficulty Difficulty);

	constexpr float MaxHealth = 100.f;
	constexpr float MaxArmor = 100.f;
	constexpr float ArmorBodyAbsorb = 0.65f;   // share of body damage taken by armor
	constexpr float ArmorHeadAbsorb = 0.35f;
	constexpr float RegenDelayS = 5.f;
	constexpr float RegenPerS = 18.f;
	constexpr int32 TeamSize = 5;
	constexpr int32 KillsToWin = 50;
	constexpr float MatchLengthS = 600.f;
	constexpr float RespawnDelayS = 3.5f;
}
