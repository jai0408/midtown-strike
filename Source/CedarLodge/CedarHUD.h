#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "CedarHUD.generated.h"

class ACedarCharacter;
class ACedarTDMGameMode;

/** Asset-free combat HUD drawn on the canvas: crosshair, hit marker, health/armor, ammo, score, timer, feed. */
UCLASS()
class CEDARLODGE_API ACedarHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

private:
	void DrawCrosshair(const ACedarCharacter* Me);
	void DrawVitals(const ACedarCharacter* Me);
	void DrawWeapon(const ACedarCharacter* Me);
	void DrawScore(const ACedarTDMGameMode* Mode);
	void DrawFeed(const ACedarTDMGameMode* Mode);
	void DrawMatchOver(const ACedarTDMGameMode* Mode);
	void DrawBar(float X, float Y, float W, float H, float Fraction, const FLinearColor& Color);
	float Ui() const;   // scale relative to a 1080 px tall screen
};
