#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "CedarTouchInput.h"
#include "CedarTouchLayoutSave.h"
#include "CedarTouchOverlay.generated.h"

/**
 * Pure-C++ multi-touch mobile control overlay and in-game layout editor.
 * Draws all controls in NativePaint with Slate primitives and drives the owning pawn
 * through ICedarTouchInput, re-querying the pawn on every event so respawns work seamlessly.
 */
UCLASS()
class CEDARLODGE_API UCedarTouchOverlay : public UUserWidget
{
	GENERATED_BODY()

public:
	/** Lets go of every held control (stick, fire, aim, look). Call before hiding the overlay: a hidden widget never
	 *  receives the touch-end events, so a finger held when the match ends would stay pressed in the next match. */
	void ReleaseAllGameplayInputs();
	explicit UCedarTouchOverlay(const FObjectInitializer& ObjectInitializer);

	UFUNCTION(BlueprintCallable, Category = "Cedar|Touch")
	void SetEditMode(bool bEnable);

	UFUNCTION(BlueprintCallable, BlueprintPure, Category = "Cedar|Touch")
	bool IsEditMode() const { return bEditMode; }

	UFUNCTION(BlueprintCallable, Category = "Cedar|Touch")
	void SaveLayout();

	UFUNCTION(BlueprintCallable, Category = "Cedar|Touch")
	void ResetLayout();

protected:
	virtual void NativeConstruct() override;
	virtual void NativeDestruct() override;
	virtual void NativeTick(const FGeometry& MyGeometry, float InDeltaTime) override;
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry,
		const FSlateRect& MyCullingRect, FSlateWindowElementList& OutDrawElements, int32 LayerId,
		const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

	virtual FReply NativeOnTouchStarted(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;
	virtual FReply NativeOnTouchMoved(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;
	virtual FReply NativeOnTouchEnded(const FGeometry& InGeometry, const FPointerEvent& InGestureEvent) override;

	// Left mouse maps to pointer index 0 so the full overlay and layout editor can be tested on Mac.
	virtual FReply NativeOnMouseButtonDown(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual FReply NativeOnMouseMove(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual FReply NativeOnMouseButtonUp(const FGeometry& InGeometry, const FPointerEvent& InMouseEvent) override;
	virtual void NativeOnMouseCaptureLost(const FCaptureLostEvent& CaptureLostEvent) override;

private:
	// Geometry & hit-testing helpers
	FVector2D GetControlCenter(ECedarTouchControl Control, const FVector2D& LocalSize) const;
	FVector2D GetControlPixelSize(ECedarTouchControl Control, const FVector2D& LocalSize) const;
	float GetControlOpacity(ECedarTouchControl Control) const;
	void GetEditButtonRect(bool bResetButton, const FVector2D& LocalSize, FVector2D& OutPos, FVector2D& OutSize) const;
	bool IsPointInControl(ECedarTouchControl Control, const FVector2D& LocalPos, const FVector2D& LocalSize, float ExtraMarginPx) const;
	TOptional<ECedarTouchControl> HitTestActionButtons(const FVector2D& LocalPos, const FVector2D& LocalSize) const;
	TOptional<ECedarTouchControl> HitTestGameplay(const FVector2D& LocalPos, const FVector2D& LocalSize) const;
	TOptional<ECedarTouchControl> HitTestEdit(const FVector2D& LocalPos, const FVector2D& LocalSize) const;
	void ClampControlCenter(ECedarTouchControl Control, const FVector2D& DesiredCenter, const FVector2D& LocalSize);

	// Shared pointer routing (used by both touch events and Mac mouse simulation)
	bool HandlePointerDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandlePointerMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandlePointerUp(int32 PointerIndex, const FVector2D& LocalSize);

	// Gameplay dispatch
	bool HandleGameplayDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandleGameplayMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandleGameplayUp(int32 PointerIndex);
	void DispatchControlPress(ECedarTouchControl Control);
	void DispatchControlRelease(ECedarTouchControl Control);
	void UpdateMoveStick(const FVector2D& LocalPos, const FVector2D& LocalSize);
	bool IsControlActive(ECedarTouchControl Control) const;
	ICedarTouchInput* GetTouchInput() const;

	// Edit mode interaction
	bool HandleEditDown(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	bool TryHandleEditToolbarTap(const FVector2D& LocalPos, const FVector2D& LocalSize);
	bool TryStartEditPinch(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandleEditMove(int32 PointerIndex, const FVector2D& LocalPos, const FVector2D& LocalSize);
	void HandleEditUp(int32 PointerIndex, const FVector2D& LocalSize);
	void UpdateEditPinch(const FVector2D& LocalSize);
	void ClearEditPointers();

	// Slate drawing helpers
	int32 DrawLookPad(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawMoveStick(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawActionButton(ECedarTouchControl Control, const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	int32 DrawEditToolbar(const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;
	void DrawCenteredLabel(const FString& Label, const FVector2D& Center, float MaxWidth, float PreferredFontSize,
		const FLinearColor& Color, const FGeometry& Geom, FSlateWindowElementList& OutDrawElements, int32 LayerId) const;

	TArray<FCedarTouchControlLayout> Controls;
	TMap<int32, ECedarTouchControl> ActivePointers;
	TMap<int32, FVector2D> PointerPositions;

	// Floating move-stick state
	bool bMoveStickActive = false;
	FVector2D MoveStickOrigin = FVector2D::ZeroVector;
	FVector2D MoveStickKnobPos = FVector2D::ZeroVector;
	FVector2D MoveStickAxis = FVector2D::ZeroVector;

	// Layout edit mode state
	bool bEditMode = false;
	TOptional<ECedarTouchControl> SelectedControl;
	int32 EditDragPointer = INDEX_NONE;
	int32 EditPinchPointer = INDEX_NONE;
	FVector2D EditDragOffset = FVector2D::ZeroVector;
	double PinchStartDistance = 1.0;
	float PinchStartSizeNorm = 0.f;

	// Tracks whether left mouse button is currently driving pointer index 0 on desktop
	bool bMousePointerActive = false;

	// Owned brushes reused in NativePaint so no allocations or dangling brush pointers occur per frame
	FSlateRoundedBoxBrush CircleBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
	FSlateRoundedBoxBrush CircleHighlightBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
	FSlateRoundedBoxBrush KnobBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
	FSlateRoundedBoxBrush LookPadBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
	FSlateRoundedBoxBrush RoundedRectBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
	FSlateRoundedBoxBrush RoundedRectHighlightBrush{ FLinearColor::White, 0.f };   // default init for UHT's vtable-helper constructor; the real constructor overrides it
};
