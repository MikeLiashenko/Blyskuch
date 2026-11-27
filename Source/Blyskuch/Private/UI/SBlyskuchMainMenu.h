#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "UI/BlyskuchPaint.h"
#include "Menu/BlyskuchMenuController.h"

class ABlyskuchMenuController;

/**
 * Landing menu: tab strip (LOBBY / STORY / MULTIPLAYER) switched with Q/E, LB/RB,
 * arrows or the mouse, a large key-art card for the selected mode, button hints and
 * a full-screen alert dialog for confirmations.
 */
class SBlyskuchMainMenu : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SBlyskuchMainMenu) {}
		SLATE_ARGUMENT(TSharedPtr<FBlyskuchUIAssets>, Assets)
		SLATE_ARGUMENT(TWeakObjectPtr<ABlyskuchMenuController>, Owner)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	void SelectTab(int32 Index, bool bPlaySound = true);
	void ActivateCurrent();
	void OpenQuitPrompt();
	void CloseModal();

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;
	virtual void OnMouseLeave(const FPointerEvent& MouseEvent) override;

private:
	struct FTab
	{
		FText Name;
		FText CardTitle;
		FText CardText;
		FText Footer;
		FLinearColor Accent;
		TArray<int32> Arts; // cycles through these key arts
		FVector2f Focus;
	};

	enum class EModal : uint8 { None, ComingSoon, Quit };
	enum class EHint : uint8 { Back, Select };

	struct FRectF
	{
		FVector2f Pos = FVector2f::ZeroVector;
		FVector2f Size = FVector2f::ZeroVector;
		bool Contains(FVector2f P) const { return P.X >= Pos.X && P.Y >= Pos.Y && P.X <= Pos.X + Size.X && P.Y <= Pos.Y + Size.Y; }
	};

	void PaintTabs(BlyskuchPaint::FCtx& C, FVector2f Size, float S, float Appear) const;
	void PaintCard(BlyskuchPaint::FCtx& C, FVector2f Size, float S, float Appear) const;
	void PaintCardArt(BlyskuchPaint::FCtx& C, int32 TabIndex, const FRectF& Card, float Alpha) const;
	void PaintHints(BlyskuchPaint::FCtx& C, FVector2f Size, float S, float Appear) const;
	void PaintModal(BlyskuchPaint::FCtx& C, FVector2f Size, float S) const;
	FVector2f PaintKeyChip(BlyskuchPaint::FCtx& C, const FString& Key, FVector2f Pos, float S, float Alpha, const FLinearColor& KeyColor) const;
	FString KeyLabel(EHint Hint) const;

	void HandleBack();
	void Play(EBlyskuchSfx Sfx, float Volume = 1.f, float Pitch = 1.f);

	TSharedPtr<FBlyskuchUIAssets> A;
	TWeakObjectPtr<ABlyskuchMenuController> Owner;
	TArray<FTab> Tabs;
	FRandomStream Rng;
	FRainField Rain;

	float Time = 0.f;
	int32 Current = 0;
	int32 Previous = 0;
	float SwitchTime = -10.f;
	float TabSlide = 0.f; // animated tab highlight position (in tab index space)

	// Story launch (fade, then the controller opens the island level).
	float LaunchTime = -1.f;
	bool bLaunched = false;

	EModal Modal = EModal::None;
	float ModalTime = 0.f;
	bool bModalClosing = false;

	bool bGamepad = false;
	int32 HoverTab = -1;
	bool bHoverCard = false;
	int32 HoverHint = -1;

	// Ambient lightning over the card.
	float NextCardFlash = 3.f;
	float CardFlashStart = -10.f;
	float PendingThunder = -1.f;
	FLightningBolt CardBolt;

	// Hit-test rects written during paint.
	mutable FRectF TabRects[3];
	mutable FRectF CardRect;
	mutable FRectF HintRects[2];
	mutable FRectF ModalButtons[2];
};
