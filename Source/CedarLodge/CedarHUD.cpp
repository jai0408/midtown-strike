#include "CedarHUD.h"

#include "CedarCharacter.h"
#include "CedarHealthComponent.h"
#include "CedarTDMGameMode.h"
#include "CedarWeaponComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"

namespace
{
	constexpr float ReferenceHeight = 540.f;   // engine fonts are small bitmaps: scale 2x at 1080p
	constexpr float HitMarkerS = 0.25f;
	const FLinearColor AlphaColor(0.35f, 0.75f, 1.f);
	const FLinearColor BravoColor(1.f, 0.4f, 0.3f);
	const FLinearColor HealthColor(0.3f, 0.95f, 0.4f);
	const FLinearColor ArmorColor(0.4f, 0.7f, 1.f);
	const FLinearColor Backing(0.f, 0.f, 0.f, 0.45f);
	const TCHAR* DifficultyNames[] = { TEXT("EASY"), TEXT("NORMAL"), TEXT("HARD"), TEXT("VERY HARD") };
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
	DrawScore(Mode);
	DrawFeed(Mode);
	if (Me && !Me->IsDead())
	{
		DrawCrosshair(Me);
		DrawVitals(Me);
		DrawWeapon(Me);
	}
	else if (!Mode->IsMatchOver())
	{
		DrawText(TEXT("RESPAWNING..."), FLinearColor::White, Canvas->ClipX * 0.45f, Canvas->ClipY * 0.45f, GEngine->GetLargeFont(), Ui());
	}
	if (Mode->IsMatchOver())
	{
		DrawMatchOver(Mode);
	}
}

void ACedarHUD::DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Color)
{
	DrawRect(Backing, X, Y, W, H);
	DrawRect(Color, X, Y, W * FMath::Clamp(Fraction, 0.f, 1.f), H);
}

void ACedarHUD::DrawCrosshair(const ACedarCharacter* Me)
{
	const UCedarWeaponComponent* W = Me->GetWeapons();
	const float Cx = Canvas->ClipX * 0.5f, Cy = Canvas->ClipY * 0.5f, S = Ui();
	const float Gap = (W->IsAiming() ? 4.f : 10.f) * S, Len = 9.f * S;
	const FLinearColor C = FLinearColor::White;
	DrawLine(Cx - Gap - Len, Cy, Cx - Gap, Cy, C, 2.f);
	DrawLine(Cx + Gap, Cy, Cx + Gap + Len, Cy, C, 2.f);
	DrawLine(Cx, Cy - Gap - Len, Cx, Cy - Gap, C, 2.f);
	DrawLine(Cx, Cy + Gap, Cx, Cy + Gap + Len, C, 2.f);
	if (GetWorld()->GetTimeSeconds() - W->GetLastHitTime() < HitMarkerS)
	{
		const float H = 8.f * S, In = 3.f * S;
		const FLinearColor Red(1.f, 0.25f, 0.2f);
		DrawLine(Cx - H, Cy - H, Cx - In, Cy - In, Red, 2.5f);
		DrawLine(Cx + H, Cy - H, Cx + In, Cy - In, Red, 2.5f);
		DrawLine(Cx - H, Cy + H, Cx - In, Cy + In, Red, 2.5f);
		DrawLine(Cx + H, Cy + H, Cx + In, Cy + In, Red, 2.5f);
	}
}

void ACedarHUD::DrawVitals(const ACedarCharacter* Me)
{
	const float S = Ui(), X = 40.f * S, Y = Canvas->ClipY - 70.f * S, W = 260.f * S, H = 14.f * S;
	DrawBar(X, Y, W, H, Me->GetHealth()->GetHealth() / CedarGame::MaxHealth, HealthColor);
	DrawBar(X, Y + H + 6.f * S, W, H * 0.6f, Me->GetHealth()->GetArmor() / CedarGame::MaxArmor, ArmorColor);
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
	if (W->IsReloading())
	{
		Text += TEXT("   RELOADING");
	}
	const float S = Ui();
	DrawText(Text, FLinearColor::White, Canvas->ClipX * 0.5f - 120.f * S, Canvas->ClipY - 60.f * S, GEngine->GetMediumFont(), S * 1.3f);
}

void ACedarHUD::DrawScore(const ACedarTDMGameMode* Mode)
{
	const float S = Ui(), Cx = Canvas->ClipX * 0.5f, Y = 18.f * S;
	const int32 Left = static_cast<int32>(Mode->GetTimeLeft());
	DrawRect(Backing, Cx - 170.f * S, Y - 6.f * S, 340.f * S, 48.f * S);
	DrawText(FString::Printf(TEXT("%d"), Mode->GetScore(ECedarTeam::Alpha)), AlphaColor, Cx - 150.f * S, Y, GEngine->GetLargeFont(), S * 1.4f);
	DrawText(FString::Printf(TEXT("%d:%02d"), Left / 60, Left % 60), FLinearColor::White, Cx - 32.f * S, Y + 4.f * S, GEngine->GetMediumFont(), S * 1.4f);
	DrawText(FString::Printf(TEXT("%d"), Mode->GetScore(ECedarTeam::Bravo)), BravoColor, Cx + 110.f * S, Y, GEngine->GetLargeFont(), S * 1.4f);
	const int32 D = FMath::Clamp(static_cast<int32>(Mode->GetDifficulty()), 0, 3);
	DrawText(FString::Printf(TEXT("FIRST TO %d  |  %s"), CedarGame::KillsToWin, DifficultyNames[D]), FLinearColor(1, 1, 1, 0.8f),
		Cx - 95.f * S, Y + 46.f * S, GEngine->GetSmallFont(), S * 1.2f);
}

void ACedarHUD::DrawFeed(const ACedarTDMGameMode* Mode)
{
	const float S = Ui();
	float Y = 120.f * S;
	for (const FCedarFeedLine& Line : Mode->GetFeed())
	{
		DrawText(Line.Text, FLinearColor::White, Canvas->ClipX - 460.f * S, Y, GEngine->GetSmallFont(), S * 1.3f);
		Y += 24.f * S;
	}
}

void ACedarHUD::DrawMatchOver(const ACedarTDMGameMode* Mode)
{
	const float S = Ui(), Cx = Canvas->ClipX * 0.5f, Cy = Canvas->ClipY * 0.5f;
	DrawRect(FLinearColor(0, 0, 0, 0.7f), Cx - 360.f * S, Cy - 220.f * S, 720.f * S, 440.f * S);
	const ECedarTeam W = Mode->GetWinner();
	const TCHAR* Banner = W == ECedarTeam::Alpha ? TEXT("VICTORY") : (W == ECedarTeam::Bravo ? TEXT("DEFEAT") : TEXT("DRAW"));
	DrawText(Banner, W == ECedarTeam::Bravo ? BravoColor : AlphaColor, Cx - 90.f * S, Cy - 200.f * S, GEngine->GetLargeFont(), S * 2.f);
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
