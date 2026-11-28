#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "CedarHUD.generated.h"

class ACedarCharacter;
class ACedarTDMGameMode;

/** Asset-free combat HUD drawn on the canvas: crosshair, scope, damage indicators, team markers, vitals, ammo, score, feed. */
UCLASS()
class CEDARLODGE_API ACedarHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

private:
	void DrawSoldierMarkers(const ACedarCharacter* Me, const ACedarTDMGameMode* Mode);
	void DrawDamageFeedback(const ACedarCharacter* Me);
	void DrawSniperScope();
	void DrawCrosshair(const ACedarCharacter* Me, const ACedarTDMGameMode* Mode);
	void DrawVitals(const ACedarCharacter* Me);
	void DrawWeapon(const ACedarCharacter* Me);
	void DrawScore(const ACedarTDMGameMode* Mode);
	void DrawFeed(const ACedarTDMGameMode* Mode);
	void DrawRespawnBanner(const ACedarTDMGameMode* Mode);
	void DrawMatchOver(const ACedarTDMGameMode* Mode);
	void DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Color);
	void DrawBackedText(const FString& Text, const FLinearColor& Color, float X, float Y, UFont* Font, float Scale,
		bool bCenterX = false, float PadX = 8.f, float PadY = 3.f);
	float Ui() const;   // scale relative to a 1080 px tall screen
};
