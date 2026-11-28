#include "CedarPlayerController.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "CedarTouchOverlay.h"
#include "Framework/Application/SlateApplication.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "HAL/IConsoleManager.h"

DEFINE_LOG_CATEGORY_STATIC(LogCedarCamera, Log, All);

namespace
{
	/** Play times (seconds) at which the control rotation is logged, for verifying the startup view. */
	constexpr float StartupLogTimes[] = { 0.5f, 2.0f, 5.0f, 12.0f };

	/** Actor tag set by Scripts/ue_sky.py on the IsSky dome that only the mobile renderer needs. */
	const FName MobileSkyDomeTag(TEXT("MobileSkyDome"));

	bool IsAppActive()
	{
		return !FSlateApplication::IsInitialized() || FSlateApplication::Get().IsActive();
	}
}

ACedarPlayerController::ACedarPlayerController()
{
	PrimaryActorTick.bCanEverTick = true;
}

void ACedarPlayerController::BeginPlay()
{
	Super::BeginPlay();
	bWasAppActive = IsAppActive();
	StartLookGrace();
	ApplyPitchLimits();
	ShowMobileSkyDome();
	CreateTouchControls();
	CreateMenu();
}

void ACedarPlayerController::CreateTouchControls()
{
	const bool bWantTouch = PLATFORM_ANDROID || PLATFORM_IOS || FParse::Param(FCommandLine::Get(), TEXT("CedarTouch"));
	bTouchEnabled = bWantTouch;
	if (!bWantTouch || !IsLocalController() || TouchOverlay != nullptr)
	{
		return;
	}
	ActivateTouchInterface(nullptr);   // remove the template's virtual joysticks; the overlay replaces them
	TouchOverlay = CreateWidget<UCedarTouchOverlay>(this, UCedarTouchOverlay::StaticClass());
	if (TouchOverlay)
	{
		TouchOverlay->AddToViewport();
	}
}

void ACedarPlayerController::ShowMobileSkyDome()
{
	UWorld* World = GetWorld();
	if (World == nullptr || World->GetFeatureLevel() > ERHIFeatureLevel::ES3_1)
	{
		return;   // desktop: the SkyAtmosphere draws the sky itself, and the opaque dome would block Lumen's sky light
	}
	int32 Shown = 0;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (!It->ActorHasTag(MobileSkyDomeTag))
		{
			continue;
		}
		if (UStaticMeshComponent* Mesh = It->FindComponentByClass<UStaticMeshComponent>())
		{
			Mesh->SetVisibility(true, true);
			++Shown;
		}
	}
	UE_LOG(LogCedarCamera, Warning, TEXT("CEDAR_SKY mobile sky dome shown=%d"), Shown);

	// Confirms on the phone (adb logcat) which device-profile values won; parent profiles can override them.
	for (const TCHAR* Name : { TEXT("r.MobileContentScaleFactor"), TEXT("r.ScreenPercentage"), TEXT("r.Shadow.CSM.MaxMobileCascades"),
		TEXT("r.Shadow.MaxCSMResolution"), TEXT("r.SkylightIntensityMultiplier") })
	{
		if (const IConsoleVariable* Var = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			UE_LOG(LogCedarCamera, Warning, TEXT("CEDAR_MOBILE %s=%s"), Name, *Var->GetString());
		}
	}
}

void ACedarPlayerController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	// No look grace here: respawning does not warp the cursor, and freezing aim for a second after every respawn
	// felt broken (startup, focus regain and leaving the menu still start the grace window).
	ApplyPitchLimits();
	ApplySettingsToPawn();   // every respawn is a new pawn
}

void ACedarPlayerController::PlayerTick(float DeltaTime)
{
	// Restart the grace window before Super::PlayerTick, which processes this frame's input: a cursor warp on
	// the first frame or on the frame the app regains focus must already be suppressed.
	const bool bAppActive = IsAppActive();
	if (!bHasTicked || (bAppActive && !bWasAppActive))
	{
		StartLookGrace();
	}
	bHasTicked = true;
	bWasAppActive = bAppActive;

	Super::PlayerTick(DeltaTime);
	UpdateMenuFlow();

	if (LookGraceFramesLeft > 0)
	{
		--LookGraceFramesLeft;
	}

	const float PrevElapsed = PlayElapsed;
	PlayElapsed += DeltaTime;
	LogStartupRotation(PrevElapsed);
}

void ACedarPlayerController::AddPitchInput(float Val)
{
	if (IsLookSuppressed())
	{
		DroppedLookInput += FMath::Abs(Val);
		return;
	}
	Super::AddPitchInput(Val);
}

void ACedarPlayerController::AddYawInput(float Val)
{
	if (IsLookSuppressed())
	{
		DroppedLookInput += FMath::Abs(Val);
		return;
	}
	Super::AddYawInput(Val);
}

bool ACedarPlayerController::IsLookSuppressed() const
{
	if (LookGraceFramesLeft > 0)
	{
		return true;
	}
	const UWorld* World = GetWorld();
	return World != nullptr && World->GetRealTimeSeconds() < LookGraceEndTime;
}

void ACedarPlayerController::StartLookGrace()
{
	// The grace window exists for the Mac's cursor warp; touch screens have none, so phones never freeze look.
#if !(PLATFORM_ANDROID || PLATFORM_IOS)
	LookGraceFramesLeft = LookGraceFrames;
	if (const UWorld* World = GetWorld())
	{
		LookGraceEndTime = World->GetRealTimeSeconds() + LookGraceSeconds;
	}
#endif
}

void ACedarPlayerController::ApplyPitchLimits()
{
	if (PlayerCameraManager == nullptr)
	{
		return;
	}
	PlayerCameraManager->ViewPitchMin = MinViewPitch;
	PlayerCameraManager->ViewPitchMax = MaxViewPitch;
}

void ACedarPlayerController::LogStartupRotation(float PrevElapsed)
{
	for (const float LogTime : StartupLogTimes)
	{
		if (PrevElapsed < LogTime && PlayElapsed >= LogTime)
		{
			const FRotator Rot = GetControlRotation().GetNormalized();
			UE_LOG(LogCedarCamera, Log, TEXT("CEDAR_CAMERA t=%.1f pitch=%.1f yaw=%.1f suppressed=%d dropped_look=%.1f"),
				PlayElapsed, Rot.Pitch, Rot.Yaw, IsLookSuppressed() ? 1 : 0, DroppedLookInput);
		}
	}
}
