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
	constexpr float LowScreenPercentage = 70.f;
	constexpr float MediumScreenPercentage = 85.f;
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
	if (TouchOverlay)
	{
		TouchOverlay->SetVisibility(ESlateVisibility::Collapsed);
	}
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
	bShowMouseCursor = bMenu;
	if (bMenu)
	{
		SetInputMode(FInputModeGameAndUI());
	}
	else
	{
		SetInputMode(FInputModeGameOnly());
	}
}

void ACedarPlayerController::MenuStartMatch(ECedarDifficulty Difficulty)
{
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
	if (TouchOverlay)
	{
		TouchOverlay->SetVisibility(ESlateVisibility::Visible);
	}
	bPostMatchShown = false;
	SetMenuInputMode(false);
}

void ACedarPlayerController::MenuReturnToMain()
{
	if (ACedarTDMGameMode* Mode = GetCedarMode(GetWorld()))
	{
		Mode->ClearMatch();
	}
	if (TouchOverlay)
	{
		TouchOverlay->SetVisibility(ESlateVisibility::Collapsed);
	}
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

void ACedarPlayerController::ApplyGraphics() const
{
	// High keeps the device profile's tuned values (95% at 1080p on the S25 Ultra, 2048 shadows); lower presets
	// trade sharpness and shadow detail for heat and battery.
	switch (Settings.Graphics)
	{
	case ECedarGraphicsQuality::Low:
		SetCVar(TEXT("r.ScreenPercentage"), LowScreenPercentage);
		SetCVar(TEXT("r.Shadow.MaxCSMResolution"), LowShadowRes);
		break;
	case ECedarGraphicsQuality::Medium:
		SetCVar(TEXT("r.ScreenPercentage"), MediumScreenPercentage);
		SetCVar(TEXT("r.Shadow.MaxCSMResolution"), MediumShadowRes);
		break;
	case ECedarGraphicsQuality::High:
		break;
	}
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
		TouchOverlay->SetVisibility(bInMatch ? ESlateVisibility::Visible : ESlateVisibility::Collapsed);
		if (Menu && !bInMatch)
		{
			Menu->ShowMain();
		}
	}
	if (Menu && !bPostMatchShown && MenuIsMatchOver())
	{
		bPostMatchShown = true;
		Menu->ShowPostMatch();
		if (TouchOverlay)
		{
			TouchOverlay->SetVisibility(ESlateVisibility::Collapsed);
		}
		SetMenuInputMode(true);
	}
}
