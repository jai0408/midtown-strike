// Main menu, settings and post-match flow for ACedarPlayerController (ICedarMenuHost).
#include "CedarPlayerController.h"

#include "CedarCharacter.h"
#include "CedarMainMenu.h"
#include "CedarSettingsSave.h"
#include "CedarTDMGameMode.h"
#include "CedarTouchOverlay.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UnrealClient.h"
#include "Misc/Paths.h"

namespace
{
	/** Render scale (percent of the device profile's resolution) per graphics preset. High keeps the tuned value. */
	constexpr float LowScreenScale = 0.75f;      // fraction of the device profile's render scale
	constexpr float MediumScreenScale = 0.9f;
	constexpr int32 LowShadowRes = 1024;
	constexpr int32 MediumShadowRes = 1536;
	// Menu backdrop: with no pawn the camera is the controller itself. Stand in the yard 30 m south of the lodge,
	// looking at it (game (0, 3, 30) -> UE (0, 3000, 300); lodge centre is due -Y).
	const FVector MenuViewLocation(0.f, 3000.f, 320.f);
	const FRotator MenuViewRotation(-2.f, -90.f, 0.f);

	void SetCVar(const TCHAR* Name, float Value)
	{
		if (IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			Var->Set(Value, ECVF_SetByCode);
		}
	}
}

static ACedarTDMGameMode* GetCedarMode(const UWorld* World)
{
	return World ? World->GetAuthGameMode<ACedarTDMGameMode>() : nullptr;
}

void ACedarPlayerController::CreateMenu()
{
	if (!IsLocalController())
	{
		return;
	}
	Settings = UCedarSettingsSave::LoadOrDefault();
	CaptureGraphicsBaseline();
	FParse::Value(FCommandLine::Get(), TEXT("CedarShot="), TestShotAtS);
	ApplyGraphics();
	const ACedarTDMGameMode* Mode = GetCedarMode(GetWorld());
	// Tests (-CedarAutoTest, -CedarQuickStart) start the match without the menu. Check the command line too:
	// this runs in BeginPlay, before the game mode's StartPlay has begun the test match.
	const TCHAR* Cmd = FCommandLine::Get();
	const bool bTestStart = FParse::Param(Cmd, TEXT("CedarQuickStart")) || FCString::Strifind(Cmd, TEXT("CedarAutoTest=")) != nullptr;
	if (Mode == nullptr || Mode->HasMatchStarted() || bTestStart)
	{
		return;
	}
	Menu = CreateWidget<UCedarMainMenu>(this, UCedarMainMenu::StaticClass());
	if (Menu)
	{
		Menu->AddToViewport(10);   // above the touch controls
		Menu->ShowMain();
		SetMenuInputMode(true);
	}
	SetTouchOverlayShown(false);
}

void ACedarPlayerController::SetMenuInputMode(bool bMenu)
{
	if (bMenu && GetPawn() == nullptr)
	{
		// With no pawn the camera manager would sit at the world origin (inside the lodge); use a fixed camera.
		if (MenuCamera == nullptr)
		{
			MenuCamera = GetWorld()->SpawnActor<ACameraActor>(MenuViewLocation, MenuViewRotation);
			if (MenuCamera)
			{
				MenuCamera->GetCameraComponent()->SetConstraintAspectRatio(false);   // fill wide phone screens, no bars
			}
		}
		if (MenuCamera)
		{
			SetViewTarget(MenuCamera);
		}
	}
	// Desktop touch testing (-CedarTouch) needs the cursor to drive the on-screen controls during play too.
	const bool bDesktopTouch = bTouchEnabled && !(PLATFORM_ANDROID || PLATFORM_IOS);
	bShowMouseCursor = bMenu || bDesktopTouch;
	if (bMenu)
	{
		SetInputMode(FInputModeGameAndUI());
	}
	else if (bDesktopTouch)
	{
		SetInputMode(FInputModeGameAndUI());
	}
	else
	{
		SetInputMode(FInputModeGameOnly());
		StartLookGrace();   // capturing the mouse warps the cursor once; drop that look delta
	}
}

void ACedarPlayerController::MenuStartMatch(ECedarDifficulty Difficulty)
{
	SetTouchOverlayShown(false);   // drop any finger still held from the menu or the last match
	Settings.Difficulty = Difficulty;
	UCedarSettingsSave::Save(Settings);
	if (ACedarTDMGameMode* Mode = GetCedarMode(GetWorld()))
	{
		Mode->BeginMatch(Difficulty);
	}
	if (Menu)
	{
		Menu->HideMenu();
	}
	SetTouchOverlayShown(bTouchEnabled);
	bPostMatchShown = false;
	SetMenuInputMode(false);
}

void ACedarPlayerController::MenuReturnToMain()
{
	if (ACedarTDMGameMode* Mode = GetCedarMode(GetWorld()))
	{
		Mode->ClearMatch();
	}
	SetTouchOverlayShown(false);
	if (Menu)
	{
		Menu->ShowMain();
	}
	bPostMatchShown = false;
	SetMenuInputMode(true);
}

void ACedarPlayerController::MenuOpenControlsEditor()
{
	if (TouchOverlay == nullptr)
	{
		// On the Mac the overlay only exists with -CedarTouch; create it on demand so the layout can still be edited.
		TouchOverlay = CreateWidget<UCedarTouchOverlay>(this, UCedarTouchOverlay::StaticClass());
		if (TouchOverlay)
		{
			TouchOverlay->AddToViewport();
		}
	}
	if (TouchOverlay == nullptr)
	{
		return;
	}
	if (Menu)
	{
		Menu->HideMenu();
	}
	TouchOverlay->SetVisibility(ESlateVisibility::Visible);
	TouchOverlay->SetEditMode(true);
	bEditingControls = true;
}

void ACedarPlayerController::MenuApplySettings(const FCedarPlayerSettings& InSettings)
{
	const bool bGraphicsChanged = InSettings.Graphics != Settings.Graphics;
	Settings = InSettings;
	UCedarSettingsSave::Save(Settings);
	ApplySettingsToPawn();
	if (bGraphicsChanged)
	{
		ApplyGraphics();
	}
}

bool ACedarPlayerController::MenuIsMatchOver() const
{
	const ACedarTDMGameMode* Mode = GetCedarMode(GetWorld());
	return Mode && Mode->IsMatchOver();
}

void ACedarPlayerController::ApplySettingsToPawn() const
{
	if (ACedarCharacter* Soldier = Cast<ACedarCharacter>(GetPawn()))
	{
		Soldier->LookSensitivity = Settings.LookSensitivity;
		Soldier->AimAssistStrength = Settings.AimAssist;
	}
}

void ACedarPlayerController::CaptureGraphicsBaseline()
{
	// The device profile's values (S25 Ultra: 95% at 1080p, 2048 shadows; Mac: 75%) are the High preset.
	if (const IConsoleVariable* Pct = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage")))
	{
		BaselineScreenPercentage = Pct->GetFloat();
	}
	if (const IConsoleVariable* Shadow = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Shadow.MaxCSMResolution")))
	{
		BaselineShadowRes = Shadow->GetInt();
	}
}

void ACedarPlayerController::ApplyGraphics() const
{
	// Lower presets scale down from the device's own tuned values, so Medium is never sharper than High.
	float Pct = BaselineScreenPercentage;
	int32 Shadow = BaselineShadowRes;
	if (Settings.Graphics == ECedarGraphicsQuality::Low)
	{
		Pct *= LowScreenScale;
		Shadow = FMath::Min(Shadow, LowShadowRes);
	}
	else if (Settings.Graphics == ECedarGraphicsQuality::Medium)
	{
		Pct *= MediumScreenScale;
		Shadow = FMath::Min(Shadow, MediumShadowRes);
	}
	SetCVar(TEXT("r.ScreenPercentage"), Pct);
	SetCVar(TEXT("r.Shadow.MaxCSMResolution"), static_cast<float>(Shadow));
}

void ACedarPlayerController::SetTouchOverlayShown(bool bShown)
{
	if (TouchOverlay == nullptr)
	{
		return;
	}
	if (!bShown)
	{
		TouchOverlay->ReleaseAllGameplayInputs();
	}
	TouchOverlay->SetVisibility(bShown ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
}

void ACedarPlayerController::UpdateTestShot()
{
	constexpr float QuitAfterShotS = 3.f;
	if (TestShotAtS <= 0.f)
	{
		return;
	}
	const float Now = GetWorld()->GetTimeSeconds();
	if (!bTestShotTaken && Now >= TestShotAtS)
	{
		const FString Path = FPaths::ProjectSavedDir() / TEXT("Screenshots") / TEXT("cedar_shot.png");
		FScreenshotRequest::RequestScreenshot(Path, true /*bShowUI*/, false /*bAddFilenameSuffix*/);
		bTestShotTaken = true;
	}
	else if (bTestShotTaken && Now >= TestShotAtS + QuitAfterShotS)
	{
		FGenericPlatformMisc::RequestExit(false);
		TestShotAtS = 0.f;
	}
}

void ACedarPlayerController::UpdateMenuFlow()
{
	UpdateTestShot();
	if (bEditingControls && TouchOverlay && !TouchOverlay->IsEditMode())
	{
		// The layout editor's DONE button saved the layout; return to the menu.
		bEditingControls = false;
		const ACedarTDMGameMode* Mode = GetCedarMode(GetWorld());
		const bool bInMatch = Mode && Mode->HasMatchStarted() && !Mode->IsMatchOver();
		// On the Mac the overlay exists only for editing; it never covers mouse play.
		SetTouchOverlayShown(bInMatch && bTouchEnabled);
		if (Menu && !bInMatch)
		{
			Menu->ShowMain();
		}
	}
	if (Menu && !bPostMatchShown && MenuIsMatchOver())
	{
		bPostMatchShown = true;
		Menu->ShowPostMatch();
		SetTouchOverlayShown(false);
		if (ACedarCharacter* Soldier = Cast<ACedarCharacter>(GetPawn()))
		{
			Soldier->ClearHeldInput();       // release events are lost once input is disabled
			Soldier->DisableInput(this);     // the match is over: no walking or shooting under the scoreboard
		}
		SetMenuInputMode(true);
	}
}
