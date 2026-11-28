#pragma once

#include "CoreMinimal.h"
#include "CedarTouchInput.h"
#include "GameFramework/SaveGame.h"
#include "CedarTouchLayoutSave.generated.h"

/** Per-control screen placement and appearance, stored normalized so layouts scale across phones. */
USTRUCT(BlueprintType)
struct CEDARLODGE_API FCedarTouchControlLayout
{
	GENERATED_BODY()

	/** Control center in normalized viewport coordinates (0..1 on each axis). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar|Touch")
	FVector2D CenterNorm = FVector2D(0.5, 0.5);

	/** Control size as a fraction of viewport height (diameter for circles, height for the look pad). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar|Touch")
	float SizeNorm = 0.12f;

	/** Visual opacity multiplier (0..1). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Cedar|Touch")
	float Opacity = 0.75f;
};

/** Persistent user layout for UCedarTouchOverlay, indexed by ECedarTouchControl. */
UCLASS()
class CEDARLODGE_API UCedarTouchLayoutSave : public USaveGame
{
	GENERATED_BODY()

public:
	static constexpr int32 CurrentVersion = 1;
	static constexpr int32 UserIndex = 0;
	static constexpr const TCHAR* SlotName = TEXT("CedarTouchLayout");

	/** One layout entry per ECedarTouchControl enumerator, indexed by static_cast<int32>(Control). */
	UPROPERTY()
	TArray<FCedarTouchControlLayout> Controls;

	/** Schema version; mismatched saves fall back to defaults so layout upgrades stay safe. */
	UPROPERTY()
	int32 Version = CurrentVersion;

	/** Returns true only when version, control count, and numeric values are all valid. */
	bool IsValidLayout() const;

	/** Landscape defaults tuned for a 2340x1080 phone while avoiding ACedarHUD elements. */
	static TArray<FCedarTouchControlLayout> MakeDefaultLayout();

	/** Loads the saved layout from SlotName/UserIndex, falling back to defaults if missing or invalid. */
	static TArray<FCedarTouchControlLayout> LoadOrDefault();

	/** Persists the given controls array to SlotName/UserIndex. */
	static bool SaveControls(const TArray<FCedarTouchControlLayout>& InControls);
};
