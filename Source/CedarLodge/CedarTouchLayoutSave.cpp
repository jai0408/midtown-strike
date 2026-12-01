#include "CedarTouchLayoutSave.h"

#include "Kismet/GameplayStatics.h"

namespace
{
	constexpr int32 ControlCount = static_cast<int32>(ECedarTouchControl::Count);

	constexpr float MinValidSizeNorm = 0.04f;
	constexpr float MaxValidSizeNorm = 1.0f;
	constexpr float MinValidOpacity = 0.05f;
	constexpr float MaxValidOpacity = 1.0f;

	// Landscape defaults for a 2340x1080 phone (HUD score sits at top centre, vitals at bottom-left edge).
	constexpr double MoveCenterX = 0.14;
	constexpr double MoveCenterY = 0.72;
	constexpr float MoveSizeNorm = 0.24f;
	constexpr float MoveOpacity = 0.70f;

	// Look pad spans the right ~55% of the screen behind the right-hand buttons.
	constexpr double LookCenterX = 0.725;
	constexpr double LookCenterY = 0.50;
	constexpr float LookSizeNorm = 0.90f;
	constexpr float LookOpacity = 0.15f;

	constexpr double FireCenterX = 0.86;
	constexpr double FireCenterY = 0.74;
	constexpr float FireSizeNorm = 0.20f;
	constexpr float FireOpacity = 0.80f;

	constexpr double AimCenterX = 0.86;
	constexpr double AimCenterY = 0.49;
	constexpr float AimSizeNorm = 0.13f;

	constexpr double JumpCenterX = 0.76;
	constexpr double JumpCenterY = 0.65;
	constexpr double CrouchCenterX = 0.75;
	constexpr double CrouchCenterY = 0.83;
	constexpr double ProneCenterX = 0.65;
	constexpr double ProneCenterY = 0.85;
	constexpr float MobilitySizeNorm = 0.12f;
	constexpr float ProneSizeNorm = 0.11f;

	// Utility buttons stack cleanly along the upper right edge clear of Aim and Fire.
	constexpr double RightColumnX = 0.945;
	constexpr double ToggleViewCenterY = 0.16;
	constexpr double SwapWeaponCenterY = 0.30;
	constexpr double ReloadCenterY = 0.44;
	constexpr double KnifeCenterY = 0.58;
	constexpr float UtilitySizeNorm = 0.10f;
	constexpr float DefaultButtonOpacity = 0.75f;

	FCedarTouchControlLayout MakeLayout(double CenterX, double CenterY, float SizeNorm, float Opacity)
	{
		FCedarTouchControlLayout Entry;
		Entry.CenterNorm = FVector2D(CenterX, CenterY);
		Entry.SizeNorm = SizeNorm;
		Entry.Opacity = Opacity;
		return Entry;
	}

	bool IsEntryValid(const FCedarTouchControlLayout& Entry)
	{
		if (!FMath::IsFinite(Entry.CenterNorm.X) || !FMath::IsFinite(Entry.CenterNorm.Y)
			|| !FMath::IsFinite(Entry.SizeNorm) || !FMath::IsFinite(Entry.Opacity))
		{
			return false;
		}
		const bool bCenterOk = Entry.CenterNorm.X >= 0.0 && Entry.CenterNorm.X <= 1.0
			&& Entry.CenterNorm.Y >= 0.0 && Entry.CenterNorm.Y <= 1.0;
		const bool bSizeOk = Entry.SizeNorm >= MinValidSizeNorm && Entry.SizeNorm <= MaxValidSizeNorm;
		const bool bOpacityOk = Entry.Opacity >= MinValidOpacity && Entry.Opacity <= MaxValidOpacity;
		return bCenterOk && bSizeOk && bOpacityOk;
	}
}

bool UCedarTouchLayoutSave::IsValidLayout() const
{
	if (Version != CurrentVersion || Controls.Num() != ControlCount)
	{
		return false;
	}
	for (const FCedarTouchControlLayout& Entry : Controls)
	{
		if (!IsEntryValid(Entry))
		{
			return false;
		}
	}
	return true;
}

TArray<FCedarTouchControlLayout> UCedarTouchLayoutSave::MakeDefaultLayout()
{
	TArray<FCedarTouchControlLayout> Defaults;
	Defaults.SetNum(ControlCount);

	Defaults[static_cast<int32>(ECedarTouchControl::MoveStick)] = MakeLayout(MoveCenterX, MoveCenterY, MoveSizeNorm, MoveOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::LookPad)] = MakeLayout(LookCenterX, LookCenterY, LookSizeNorm, LookOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Fire)] = MakeLayout(FireCenterX, FireCenterY, FireSizeNorm, FireOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Aim)] = MakeLayout(AimCenterX, AimCenterY, AimSizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Crouch)] = MakeLayout(CrouchCenterX, CrouchCenterY, MobilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Jump)] = MakeLayout(JumpCenterX, JumpCenterY, MobilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Reload)] = MakeLayout(RightColumnX, ReloadCenterY, UtilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::SwapWeapon)] = MakeLayout(RightColumnX, SwapWeaponCenterY, UtilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Knife)] = MakeLayout(RightColumnX, KnifeCenterY, UtilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::ToggleView)] = MakeLayout(RightColumnX, ToggleViewCenterY, UtilitySizeNorm, DefaultButtonOpacity);
	Defaults[static_cast<int32>(ECedarTouchControl::Prone)] = MakeLayout(ProneCenterX, ProneCenterY, ProneSizeNorm, DefaultButtonOpacity);

	return Defaults;
}

TArray<FCedarTouchControlLayout> UCedarTouchLayoutSave::LoadOrDefault()
{
	const FString Slot(SlotName);
	if (!UGameplayStatics::DoesSaveGameExist(Slot, UserIndex))
	{
		return MakeDefaultLayout();
	}
	const UCedarTouchLayoutSave* Loaded = Cast<UCedarTouchLayoutSave>(UGameplayStatics::LoadGameFromSlot(Slot, UserIndex));
	if (Loaded == nullptr)
	{
		return MakeDefaultLayout();
	}
	if (Loaded->IsValidLayout())
	{
		return Loaded->Controls;
	}
	// Migrate v1 layouts (pre-Prone) by preserving the player's customized positions and appending the default Prone button.
	if (Loaded->Version == 1 && Loaded->Controls.Num() == ControlCount - 1)
	{
		bool bV1EntriesOk = true;
		for (const FCedarTouchControlLayout& Entry : Loaded->Controls)
		{
			if (!IsEntryValid(Entry))
			{
				bV1EntriesOk = false;
				break;
			}
		}
		if (bV1EntriesOk)
		{
			TArray<FCedarTouchControlLayout> Migrated = Loaded->Controls;
			Migrated.Add(MakeLayout(ProneCenterX, ProneCenterY, ProneSizeNorm, DefaultButtonOpacity));
			return Migrated;
		}
	}
	return MakeDefaultLayout();
}

bool UCedarTouchLayoutSave::SaveControls(const TArray<FCedarTouchControlLayout>& InControls)
{
	if (InControls.Num() != ControlCount)
	{
		return false;
	}
	UCedarTouchLayoutSave* SaveObject = Cast<UCedarTouchLayoutSave>(UGameplayStatics::CreateSaveGameObject(StaticClass()));
	if (SaveObject == nullptr)
	{
		return false;
	}
	SaveObject->Version = CurrentVersion;
	SaveObject->Controls = InControls;
	return UGameplayStatics::SaveGameToSlot(SaveObject, FString(SlotName), UserIndex);
}
