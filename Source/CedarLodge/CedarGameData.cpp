#include "CedarTypes.h"

namespace
{
	FCedarWeaponSpec MakeWeapon(const TCHAR* Name, float Damage, float RangeM, float FalloffStartM, float FalloffMin,
		float Rpm, int32 Mag, int32 Reserve, float ReloadS, float HipSpread, float AdsSpread, float AdsFov, float Recoil, bool bAuto)
	{
		FCedarWeaponSpec Spec;
		Spec.Name = Name;
		Spec.Damage = Damage;
		Spec.RangeCm = RangeM * 100.f;
		Spec.FalloffStartCm = FalloffStartM * 100.f;
		Spec.FalloffMinFraction = FalloffMin;
		Spec.FireIntervalS = 60.f / Rpm;
		Spec.MagazineSize = Mag;
		Spec.ReserveAmmo = Reserve;
		Spec.ReloadS = ReloadS;
		Spec.HipSpreadDeg = HipSpread;
		Spec.AdsSpreadDeg = AdsSpread;
		Spec.AdsFov = AdsFov;
		Spec.RecoilPitchDeg = Recoil;
		Spec.bAutomatic = bAuto;
		return Spec;
	}

	// Tuned for a 176 m map and 100 HP: rifle kills in 4-5 body shots, sniper one-shots the head and
	// two-shots the body, pistol is a 6-shot sidearm, the knife kills in two swings (one from behind is not modelled).
	const FCedarWeaponSpec WeaponSpecs[] = {
		//          name          dmg  range falloff min  rpm  mag  res  reload hip  ads  fov  recoil auto
		MakeWeapon(TEXT("Rifle"),  26.f, 120.f, 35.f, 0.7f, 720.f, 30, 120, 2.2f, 2.6f, 0.6f, 62.f, 0.45f, true),
		MakeWeapon(TEXT("Pistol"), 20.f, 60.f, 18.f, 0.6f, 400.f, 12, 48, 1.4f, 2.2f, 0.9f, 70.f, 0.9f, false),
		MakeWeapon(TEXT("Sniper"), 95.f, 250.f, 150.f, 0.9f, 45.f, 5, 20, 3.0f, 7.0f, 0.05f, 22.f, 4.0f, false),
		MakeWeapon(TEXT("Knife"),  55.f, 1.8f, 1.8f, 1.0f, 100.f, 0, 0, 0.0f, 0.0f, 0.0f, 90.f, 0.0f, false),
	};
	static_assert(UE_ARRAY_COUNT(WeaponSpecs) == static_cast<int32>(ECedarWeapon::Count), "one spec per weapon");

	FCedarDifficultySpec MakeDifficulty(float ReactionS, float AimErrorDeg, float SightM, float FovDeg, float HearingM,
		int32 Burst, float BurstPause, float Cover, float Flank, bool bSuppress, float RetreatHp, float HeadBias, float SettleS)
	{
		FCedarDifficultySpec Spec;
		Spec.ReactionS = ReactionS;
		Spec.AimErrorDeg = AimErrorDeg;
		Spec.SightRangeCm = SightM * 100.f;
		Spec.SightHalfAngleDeg = FovDeg * 0.5f;
		Spec.HearingRangeCm = HearingM * 100.f;
		Spec.BurstRounds = Burst;
		Spec.BurstPauseS = BurstPause;
		Spec.CoverChance = Cover;
		Spec.FlankChance = Flank;
		Spec.bSuppress = bSuppress;
		Spec.RetreatHealth = RetreatHp;
		Spec.HeadshotBias = HeadBias;
		Spec.AimSettleS = SettleS;
		return Spec;
	}

	// Planned with Antigravity: harder bots notice sooner, see further and wider, aim tighter, fire disciplined
	// bursts, use cover and flanks more, and break contact earlier to regenerate (like trained soldiers do).
	const FCedarDifficultySpec DifficultySpecs[] = {
		//              react  aim   sight fov  hear burst pause cover flank suppress retreat head  settle
		MakeDifficulty(0.75f, 6.5f, 55.f, 80.f, 25.f, 3, 1.10f, 0.35f, 0.15f, false, 20.f, 0.00f, 1.2f),
		MakeDifficulty(0.45f, 3.8f, 75.f, 95.f, 40.f, 5, 0.70f, 0.65f, 0.35f, true, 35.f, 0.08f, 0.8f),
		MakeDifficulty(0.25f, 2.0f, 95.f, 110.f, 55.f, 6, 0.45f, 0.85f, 0.55f, true, 45.f, 0.18f, 0.5f),
		MakeDifficulty(0.14f, 1.0f, 115.f, 125.f, 70.f, 7, 0.30f, 0.95f, 0.75f, true, 55.f, 0.30f, 0.3f),
	};
}

namespace CedarGame
{
	const FCedarWeaponSpec& GetWeaponSpec(ECedarWeapon Weapon)
	{
		const int32 Index = FMath::Clamp(static_cast<int32>(Weapon), 0, UE_ARRAY_COUNT(WeaponSpecs) - 1);
		return WeaponSpecs[Index];
	}

	const FCedarDifficultySpec& GetDifficultySpec(ECedarDifficulty Difficulty)
	{
		const int32 Index = FMath::Clamp(static_cast<int32>(Difficulty), 0, UE_ARRAY_COUNT(DifficultySpecs) - 1);
		return DifficultySpecs[Index];
	}
}
