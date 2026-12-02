#include "CedarHUD.h"

#include "CedarCharacter.h"
#include "CedarHealthComponent.h"
#include "CedarTDMGameMode.h"
#include "CedarWeaponComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

namespace
{
	constexpr float ReferenceHeight = 540.f;   // engine fonts are small bitmaps: scale 2x at 1080p
	constexpr float HitMarkerS = 0.25f;
	constexpr float DamageVignetteS = 0.65f;
	constexpr float DamageArrowS = 1.6f;
	constexpr float KillBannerS = 2.0f;
	constexpr float AllyMarkerMaxDistCm = 8500.f;
	constexpr float AllyNameMaxDistCm = 4500.f;
	constexpr float EnemyMarkerMaxDistCm = 6500.f;
	const FLinearColor AlphaColor(0.35f, 0.75f, 1.f);
	const FLinearColor BravoColor(1.f, 0.36f, 0.28f);
	const FLinearColor HealthColor(0.3f, 0.95f, 0.4f);
	const FLinearColor LowHealthColor(1.f, 0.3f, 0.25f);
	const FLinearColor ArmorColor(0.4f, 0.7f, 1.f);
	const FLinearColor GoldColor(1.f, 0.85f, 0.25f);
	const FLinearColor Backing(0.03f, 0.05f, 0.08f, 0.62f);
	const FLinearColor CalloutTextColor(0.75f, 0.86f, 0.96f, 0.95f);
	const TCHAR* DifficultyNames[] = { TEXT("EASY"), TEXT("NORMAL"), TEXT("HARD"), TEXT("VERY HARD") };

	FString FindSoldierSlotName(const ACedarTDMGameMode* Mode, const ACedarCharacter* Soldier)
	{
		for (const FCedarSlot& Slot : Mode->GetSlots())
		{
			if (Slot.Pawn.Get() == Soldier)
			{
				return Slot.Name;
			}
		}
		return FString();
	}
}

float ACedarHUD::Ui() const { return Canvas ? Canvas->ClipY / ReferenceHeight : 1.f; }

void ACedarHUD::DrawHUD()
{
	Super::DrawHUD();
	const ACedarTDMGameMode* Mode = GetWorld()->GetAuthGameMode<ACedarTDMGameMode>();
	const ACedarCharacter* Me = Cast<ACedarCharacter>(GetOwningPawn());
	if (Mode == nullptr || !Mode->HasMatchStarted())
	{
		return;   // the main menu is showing
	}
	if (Me && !Me->IsDead() && !Mode->IsMatchOver())
	{
		DrawSoldierMarkers(Me, Mode);
		DrawDamageFeedback(Me);
		if (Me->IsSniperScoped())
		{
			DrawSniperScope();
		}
		DrawCrosshair(Me, Mode);
		DrawVitals(Me);
		DrawWeapon(Me);
	}
	else if (!Mode->IsMatchOver())
	{
		DrawRespawnBanner(Mode);
	}
	DrawScore(Mode);
	if (!Mode->IsMatchOver())
	{
		DrawFeed(Mode);
	}
	else
	{
		DrawMatchOver(Mode);
	}
}

void ACedarHUD::DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Color)
{
	DrawRect(Backing, X, Y, W, H);
	DrawRect(Color, X, Y, W * FMath::Clamp(Fraction, 0.f, 1.f), H);
}

void ACedarHUD::DrawBackedText(const FString& Text, const FLinearColor& Color, float X, float Y, UFont* Font, float Scale,
	bool bCenterX, float PadX, float PadY)
{
	float TextW = 0.f, TextH = 0.f;
	GetTextSize(Text, TextW, TextH, Font, Scale);
	const float DrawX = bCenterX ? (X - TextW * 0.5f) : X;
	DrawRect(Backing, DrawX - PadX, Y - PadY, TextW + PadX * 2.f, TextH + PadY * 2.f);
	DrawText(Text, Color, DrawX, Y, Font, Scale);
}

void ACedarHUD::DrawSoldierMarkers(const ACedarCharacter* Me, const ACedarTDMGameMode* Mode)
{
	const APlayerController* PC = GetOwningPlayerController();
	if (PC == nullptr)
	{
		return;
	}
	FVector CamLoc;
	FRotator CamRot;
	PC->GetPlayerViewPoint(CamLoc, CamRot);
	const float S = Ui();

	for (const ACedarCharacter* Other : Mode->GetSoldiers())
	{
		if (Other == nullptr || Other == Me || Other->IsDead())
		{
			continue;
		}
		const bool bAlly = Other->GetTeam() == Me->GetTeam();
		const float Dist = FVector::Dist(CamLoc, Other->GetActorLocation());
		if (Dist > (bAlly ? AllyMarkerMaxDistCm : EnemyMarkerMaxDistCm))
		{
			continue;
		}
		const FVector HeadPos = Other->GetActorLocation() + FVector(0.f, 0.f, 108.f);
		const FVector Proj = Canvas->Project(HeadPos);
		if (Proj.Z <= 0.f || Proj.X < 0.f || Proj.X > Canvas->ClipX || Proj.Y < 0.f || Proj.Y > Canvas->ClipY)
		{
			continue;
		}

		if (bAlly)
		{
			const float Sz = 5.f * S;
			DrawLine(Proj.X - Sz, Proj.Y - Sz, Proj.X, Proj.Y, AlphaColor, 2.f);
			DrawLine(Proj.X + Sz, Proj.Y - Sz, Proj.X, Proj.Y, AlphaColor, 2.f);
			if (Dist <= AllyNameMaxDistCm)
			{
				const FString Name = FindSoldierSlotName(Mode, Other);
				if (!Name.IsEmpty())
				{
					DrawBackedText(Name, AlphaColor, Proj.X, Proj.Y - 22.f * S, GEngine->GetSmallFont(), S * 0.95f, true, 5.f * S, 1.5f * S);
				}
			}
			continue;
		}

		// Enemy: draw marker + health bar only when the player has line of sight to the enemy's chest.
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(CedarHudMarker), false, Me);
		Params.AddIgnoredActor(Other);
		const FVector Chest = Other->GetActorLocation() + FVector(0.f, 0.f, 35.f);
		if (GetWorld()->LineTraceSingleByChannel(Hit, CamLoc, Chest, ECC_Visibility, Params))
		{
			continue;
		}
		const float Sz = 5.f * S;
		DrawLine(Proj.X - Sz, Proj.Y - Sz - 6.f * S, Proj.X, Proj.Y - 6.f * S, BravoColor, 2.2f);
		DrawLine(Proj.X + Sz, Proj.Y - Sz - 6.f * S, Proj.X, Proj.Y - 6.f * S, BravoColor, 2.2f);
		const float BarW = 36.f * S, BarH = 4.f * S;
		DrawBar(Proj.X - BarW * 0.5f, Proj.Y - 4.f * S, BarW, BarH,
			Other->GetHealth()->GetHealth() / CedarGame::MaxHealth, BravoColor);
	}
}

void ACedarHUD::DrawDamageFeedback(const ACedarCharacter* Me)
{
	const UWorld* World = GetWorld();
	const APlayerController* PC = GetOwningPlayerController();
	if (World == nullptr || PC == nullptr)
	{
		return;
	}
	const double Now = World->GetTimeSeconds();
	const float S = Ui();

	// Screen-edge crimson flash on recent hit or persistent subtle border when critically low on HP.
	const float SinceHit = static_cast<float>(Now - Me->GetLastDamagedTime());
	float EdgeAlpha = SinceHit < DamageVignetteS ? (1.f - SinceHit / DamageVignetteS) * 0.40f : 0.f;
	if (Me->GetHealth()->GetHealth() < 35.f)
	{
		const float Pulse = 0.5f + 0.5f * FMath::Sin(static_cast<float>(Now) * 6.f);
		EdgeAlpha = FMath::Max(EdgeAlpha, 0.14f + 0.12f * Pulse);
	}
	if (EdgeAlpha > 0.01f)
	{
		const FLinearColor Vig(0.85f, 0.05f, 0.05f, EdgeAlpha);
		const float Edge = 18.f * S;
		DrawRect(Vig, 0.f, 0.f, Canvas->ClipX, Edge);
		DrawRect(Vig, 0.f, Canvas->ClipY - Edge, Canvas->ClipX, Edge);
		DrawRect(Vig, 0.f, Edge, Edge, Canvas->ClipY - Edge * 2.f);
		DrawRect(Vig, Canvas->ClipX - Edge, Edge, Edge, Canvas->ClipY - Edge * 2.f);
	}

	// Directional damage arrows around the crosshair pointing toward recent attackers.
	FVector CamLoc;
	FRotator CamRot;
	PC->GetPlayerViewPoint(CamLoc, CamRot);
	const float Cx = Canvas->ClipX * 0.5f;
	const float Cy = Canvas->ClipY * 0.5f;
	const float RingR = 72.f * S;
	for (const FCedarDamageMarker& Marker : Me->GetRecentDamage())
	{
		const float Age = static_cast<float>(Now - Marker.Time);
		if (Age > DamageArrowS)
		{
			continue;
		}
		const float Alpha = 1.f - Age / DamageArrowS;
		const float SourceYaw = (Marker.SourceLocation - Me->GetActorLocation()).Rotation().Yaw;
		const float RelYawRad = FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(CamRot.Yaw, SourceYaw));
		// RelYaw = 0 -> top (up on screen); +90 deg (right) -> +X on screen.
		const FVector2D Dir(FMath::Sin(RelYawRad), -FMath::Cos(RelYawRad));
		const FVector2D Perp(-Dir.Y, Dir.X);
		const FVector2D Tip = FVector2D(Cx, Cy) + Dir * (RingR + 14.f * S);
		const FVector2D BaseA = FVector2D(Cx, Cy) + Dir * RingR + Perp * (9.f * S);
		const FVector2D BaseB = FVector2D(Cx, Cy) + Dir * RingR - Perp * (9.f * S);
		const FLinearColor ArrowColor(1.f, 0.18f, 0.14f, Alpha * 0.95f);
		DrawLine(BaseA.X, BaseA.Y, Tip.X, Tip.Y, ArrowColor, 3.5f);
		DrawLine(BaseB.X, BaseB.Y, Tip.X, Tip.Y, ArrowColor, 3.5f);
	}
}

void ACedarHUD::DrawSniperScope()
{
	const float W = Canvas->ClipX;
	const float H = Canvas->ClipY;
	const float Cx = W * 0.5f;
	const float Cy = H * 0.5f;
	const float S = Ui();
	const float ApertureHalf = H * 0.44f;
	const FLinearColor ScopeBlack(0.01f, 0.01f, 0.02f, 0.95f);

	// Frame the central scope window with dark blackout bands on the sides and top/bottom.
	const float SideW = FMath::Max(0.f, Cx - ApertureHalf);
	const float BandH = FMath::Max(0.f, Cy - ApertureHalf);
	DrawRect(ScopeBlack, 0.f, 0.f, SideW, H);
	DrawRect(ScopeBlack, W - SideW, 0.f, SideW, H);
	DrawRect(ScopeBlack, SideW, 0.f, W - SideW * 2.f, BandH);
	DrawRect(ScopeBlack, SideW, H - BandH, W - SideW * 2.f, BandH);

	// Crisp stadia lines & mil-dots.
	const FLinearColor Reticle(0.05f, 0.05f, 0.05f, 0.92f);
	DrawLine(Cx - ApertureHalf, Cy, Cx + ApertureHalf, Cy, Reticle, 1.5f);
	DrawLine(Cx, Cy - ApertureHalf, Cx, Cy + ApertureHalf, Reticle, 1.5f);
	for (int32 i = 1; i <= 4; ++i)
	{
		const float Off = i * 32.f * S;
		const float Tick = 5.f * S;
		DrawLine(Cx - Off, Cy - Tick, Cx - Off, Cy + Tick, Reticle, 1.5f);
		DrawLine(Cx + Off, Cy - Tick, Cx + Off, Cy + Tick, Reticle, 1.5f);
		DrawLine(Cx - Tick, Cy - Off, Cx + Tick, Cy - Off, Reticle, 1.5f);
		DrawLine(Cx - Tick, Cy + Off, Cx + Tick, Cy + Off, Reticle, 1.5f);
	}
	const float Dot = 3.f * S;
	DrawRect(BravoColor, Cx - Dot * 0.5f, Cy - Dot * 0.5f, Dot, Dot);
}

void ACedarHUD::DrawCrosshair(const ACedarCharacter* Me, const ACedarTDMGameMode* Mode)
{
	const UCedarWeaponComponent* W = Me->GetWeapons();
	const float Cx = Canvas->ClipX * 0.5f, Cy = Canvas->ClipY * 0.5f, S = Ui();

	if (!Me->IsSniperScoped())
	{
		const float Gap = (W->IsAiming() ? 4.f : (Me->IsProne() ? 5.f : (Me->bIsCrouched ? 7.f : 10.f))) * S;
		const float Len = 9.f * S;
		const FLinearColor Shadow(0.f, 0.f, 0.f, 0.7f);
		const FLinearColor C = FLinearColor::White;
		// Subtle shadow behind crosshair ticks keeps aim legible against bright sky and gravel.
		DrawLine(Cx - Gap - Len, Cy + 1.f, Cx - Gap, Cy + 1.f, Shadow, 3.f);
		DrawLine(Cx + Gap, Cy + 1.f, Cx + Gap + Len, Cy + 1.f, Shadow, 3.f);
		DrawLine(Cx + 1.f, Cy - Gap - Len, Cx + 1.f, Cy - Gap, Shadow, 3.f);
		DrawLine(Cx + 1.f, Cy + Gap, Cx + 1.f, Cy + Gap + Len, Shadow, 3.f);
		DrawLine(Cx - Gap - Len, Cy, Cx - Gap, Cy, C, 2.f);
		DrawLine(Cx + Gap, Cy, Cx + Gap + Len, Cy, C, 2.f);
		DrawLine(Cx, Cy - Gap - Len, Cx, Cy - Gap, C, 2.f);
		DrawLine(Cx, Cy + Gap, Cx, Cy + Gap + Len, C, 2.f);
	}

	const double Now = GetWorld()->GetTimeSeconds();
	if (Now - W->GetLastHitTime() < HitMarkerS)
	{
		const float H = 10.f * S, In = 3.5f * S;
		const FLinearColor HitCol = W->WasLastHitHeadshot() ? GoldColor : BravoColor;
		DrawLine(Cx - H, Cy - H, Cx - In, Cy - In, HitCol, 3.2f);
		DrawLine(Cx + H, Cy - H, Cx + In, Cy - In, HitCol, 3.2f);
		DrawLine(Cx - H, Cy + H, Cx - In, Cy + In, HitCol, 3.2f);
		DrawLine(Cx + H, Cy + H, Cx + In, Cy + In, HitCol, 3.2f);
	}

	float UnderY = Cy + 32.f * S;
	if (W->IsReloading())
	{
		const float BarW = 120.f * S, BarH = 7.f * S;
		DrawBar(Cx - BarW * 0.5f, UnderY, BarW, BarH, W->GetReloadProgress(), GoldColor);
		DrawBackedText(TEXT("RELOADING"), GoldColor, Cx, UnderY + BarH + 6.f * S, GEngine->GetSmallFont(), S * 1.05f, true, 6.f * S, 2.f * S);
		UnderY += 32.f * S;
	}

	if (Now - Mode->GetPlayerKillTime() < KillBannerS && !Mode->GetLastPlayerVictim().IsEmpty())
	{
		const bool bHs = Mode->WasPlayerKillHeadshot();
		const FString KillText = FString::Printf(TEXT("%s  %s"), bHs ? TEXT("HEADSHOT") : TEXT("ELIMINATED"), *Mode->GetLastPlayerVictim());
		DrawBackedText(KillText, bHs ? GoldColor : AlphaColor, Cx, UnderY, GEngine->GetSmallFont(), S * 1.15f, true, 10.f * S, 3.f * S);
	}
}

void ACedarHUD::DrawVitals(const ACedarCharacter* Me)
{
	const float S = Ui(), X = 32.f * S, Y = Canvas->ClipY - 68.f * S, W = 250.f * S, H = 15.f * S;
	const float Hp = Me->GetHealth()->GetHealth();
	const float Armor = Me->GetHealth()->GetArmor();
	const float BoxH = (Armor > 0.f ? 52.f : 40.f) * S;
	DrawRect(Backing, X - 10.f * S, Y - 24.f * S, W + 20.f * S, BoxH + 14.f * S);

	const FLinearColor HpCol = Hp < 35.f ? LowHealthColor : HealthColor;
	DrawText(FString::Printf(TEXT("HP %d"), FMath::CeilToInt(Hp)), FLinearColor::White, X, Y - 20.f * S, GEngine->GetSmallFont(), S * 1.1f);
	if (Me->IsProne())
	{
		DrawText(TEXT("PRONE"), GoldColor, X + W - 56.f * S, Y - 20.f * S, GEngine->GetSmallFont(), S * 1.05f);
	}
	else if (Me->bIsCrouched)
	{
		DrawText(TEXT("CROUCH"), GoldColor, X + W - 64.f * S, Y - 20.f * S, GEngine->GetSmallFont(), S * 1.05f);
	}
	DrawBar(X, Y, W, H, Hp / CedarGame::MaxHealth, HpCol);
	if (Armor > 0.f)
	{
		DrawBar(X, Y + H + 6.f * S, W, H * 0.6f, Armor / CedarGame::MaxArmor, ArmorColor);
	}
}

void ACedarHUD::DrawWeapon(const ACedarCharacter* Me)
{
	const UCedarWeaponComponent* W = Me->GetWeapons();
	const FCedarWeaponSpec& Spec = W->GetSpec();
	FString Text = Spec.Name;
	if (Spec.MagazineSize > 0)
	{
		Text += FString::Printf(TEXT("   %d / %d"), W->GetState().Magazine, W->GetState().Reserve);
	}
	const float S = Ui();
	const FLinearColor Col = (Spec.MagazineSize > 0 && W->GetState().Magazine == 0) ? BravoColor : FLinearColor::White;
	DrawBackedText(Text, Col, Canvas->ClipX * 0.5f, Canvas->ClipY - 74.f * S, GEngine->GetMediumFont(), S * 1.25f, true, 14.f * S, 5.f * S);
}

void ACedarHUD::DrawScore(const ACedarTDMGameMode* Mode)
{
	const float S = Ui(), Cx = Canvas->ClipX * 0.5f, Y = 18.f * S;
	const int32 Left = static_cast<int32>(Mode->GetTimeLeft());
	DrawRect(Backing, Cx - 170.f * S, Y - 6.f * S, 340.f * S, 48.f * S);

	const FString AlphaStr = FString::Printf(TEXT("%d"), Mode->GetScore(ECedarTeam::Alpha));
	const FString TimeStr = FString::Printf(TEXT("%d:%02d"), Left / 60, Left % 60);
	const FString BravoStr = FString::Printf(TEXT("%d"), Mode->GetScore(ECedarTeam::Bravo));
	float W1 = 0.f, H1 = 0.f, W2 = 0.f, H2 = 0.f, W3 = 0.f, H3 = 0.f;
	GetTextSize(AlphaStr, W1, H1, GEngine->GetLargeFont(), S * 1.4f);
	GetTextSize(TimeStr, W2, H2, GEngine->GetMediumFont(), S * 1.4f);
	GetTextSize(BravoStr, W3, H3, GEngine->GetLargeFont(), S * 1.4f);
	DrawText(AlphaStr, AlphaColor, Cx - 115.f * S - W1 * 0.5f, Y, GEngine->GetLargeFont(), S * 1.4f);
	DrawText(TimeStr, FLinearColor::White, Cx - W2 * 0.5f, Y + 4.f * S, GEngine->GetMediumFont(), S * 1.4f);
	DrawText(BravoStr, BravoColor, Cx + 115.f * S - W3 * 0.5f, Y, GEngine->GetLargeFont(), S * 1.4f);

	const int32 D = FMath::Clamp(static_cast<int32>(Mode->GetDifficulty()), 0, 3);
	const FString SubStr = FString::Printf(TEXT("FIRST TO %d  |  %s"), CedarGame::KillsToWin, DifficultyNames[D]);
	DrawBackedText(SubStr, FLinearColor(1.f, 1.f, 1.f, 0.9f), Cx, Y + 48.f * S, GEngine->GetSmallFont(), S * 1.05f, true, 10.f * S, 2.f * S);
}

void ACedarHUD::DrawFeed(const ACedarTDMGameMode* Mode)
{
	const float S = Ui();
	const float X = 24.f * S;
	float Y = 22.f * S;
	for (const FCedarFeedLine& Line : Mode->GetFeed())
	{
		const bool bKill = Line.Text.Contains(TEXT(" > ")) || Line.Text.Contains(TEXT("[HEADSHOT]"));
		const FLinearColor Col = bKill
			? (Line.Text.Contains(TEXT("[HEADSHOT]")) ? GoldColor : FLinearColor::White)
			: CalloutTextColor;
		DrawBackedText(Line.Text, Col, X, Y, GEngine->GetSmallFont(), S * 1.15f, false, 8.f * S, 2.5f * S);
		Y += 24.f * S;
	}
}

void ACedarHUD::DrawRespawnBanner(const ACedarTDMGameMode* Mode)
{
	const float S = Ui(), Cx = Canvas->ClipX * 0.5f, Cy = Canvas->ClipY * 0.44f;
	const double SinceDeath = GetWorld()->GetTimeSeconds() - Mode->GetPlayerDeathTime();
	const float LeftS = FMath::Max(0.1f, CedarGame::RespawnDelayS - static_cast<float>(SinceDeath));
	if (!Mode->GetLastPlayerKilledBy().IsEmpty() && SinceDeath <= CedarGame::RespawnDelayS + 1.f)
	{
		const FString KilledMsg = FString::Printf(TEXT("KILLED BY %s%s"),
			*Mode->GetLastPlayerKilledBy(), Mode->WasPlayerKilledByHeadshot() ? TEXT("  [HEADSHOT]") : TEXT(""));
		DrawBackedText(KilledMsg, BravoColor, Cx, Cy - 34.f * S, GEngine->GetMediumFont(), S * 1.3f, true, 16.f * S, 6.f * S);
	}
	DrawBackedText(FString::Printf(TEXT("RESPAWNING IN %.1fs"), LeftS), FLinearColor::White, Cx, Cy + 6.f * S,
		GEngine->GetLargeFont(), S * 1.1f, true, 16.f * S, 6.f * S);
}

void ACedarHUD::DrawMatchOver(const ACedarTDMGameMode* Mode)
{
	const float S = Ui(), Cx = Canvas->ClipX * 0.5f, Cy = Canvas->ClipY * 0.5f;
	DrawRect(FLinearColor(0, 0, 0, 0.72f), Cx - 360.f * S, Cy - 220.f * S, 720.f * S, 440.f * S);
	const ECedarTeam W = Mode->GetWinner();
	const TCHAR* Banner = W == ECedarTeam::Alpha ? TEXT("VICTORY") : (W == ECedarTeam::Bravo ? TEXT("DEFEAT") : TEXT("DRAW"));
	float BannerW = 0.f, BannerH = 0.f;
	GetTextSize(Banner, BannerW, BannerH, GEngine->GetLargeFont(), S * 2.f);
	DrawText(Banner, W == ECedarTeam::Bravo ? BravoColor : AlphaColor, Cx - BannerW * 0.5f, Cy - 200.f * S, GEngine->GetLargeFont(), S * 2.f);
	int32 Rows[2] = { 0, 0 };   // one column per team, one row per soldier
	for (const FCedarSlot& Slot : Mode->GetSlots())
	{
		const bool bAlpha = Slot.Team == ECedarTeam::Alpha;
		const float X = bAlpha ? Cx - 330.f * S : Cx + 30.f * S;
		const float RowY = Cy - 120.f * S + Rows[bAlpha ? 0 : 1]++ * 34.f * S;
		DrawText(FString::Printf(TEXT("%-6s  %2d / %2d  (%d HS)"), *Slot.Name, Slot.Kills, Slot.Deaths, Slot.Headshots),
			bAlpha ? AlphaColor : BravoColor, X, RowY, GEngine->GetMediumFont(), S * 1.2f);
	}
}
