#pragma once

#include "CoreMinimal.h"
#include "Widgets/SLeafWidget.h"
#include "UI/BlyskuchPaint.h"

class ABlyskuchMenuController;

/**
 * Boot sequence: the intro film (Content/Movies/Intro.mp4, rendered in-engine by Tools/intro) with its
 * soundtrack S_IntroScore; a lightning strike reveals the XCollider logo over it, a second strike the
 * BLYSKUCH title, then the menu takes over. Without the film: a painted stormy sky. Any key skips ahead.
 */
class SBlyskuchIntro : public SLeafWidget
{
public:
	SLATE_BEGIN_ARGS(SBlyskuchIntro) {}
		SLATE_ARGUMENT(TSharedPtr<FBlyskuchUIAssets>, Assets)
		SLATE_ARGUMENT(TWeakObjectPtr<ABlyskuchMenuController>, Owner)
		SLATE_EVENT(FSimpleDelegate, OnFinished)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	// Timeline (seconds)
	static constexpr float TStrike = 5.0f;   // bolt hits, XCollider logo appears
	static constexpr float TLogoOut = 8.6f;  // studio logo fades away
	static constexpr float TTitle = 11.0f;   // second strike, BLYSKUCH title
	static constexpr float TEnd = 16.5f;     // hand over to the main menu

	void SkipAhead();
	float GetTime() const { return Time; }

	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(1920, 1080); }
	virtual bool SupportsKeyboardFocus() const override { return true; }
	virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override;
	virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override;

private:
	struct FEvent
	{
		float Time;
		bool bAlwaysRun; // still executed when the viewer skips past it (music/rain state)
		TFunction<void()> Action;
		bool bFired = false;
	};

	/** A soft, out-of-focus background flash. */
	struct FAmbientFlash
	{
		float Start;
		int32 Bolt;
		float X;
		float Strength;
		float Scale;
		bool bFlip;
	};

	void BuildTimeline();
	void JumpTo(float NewTime);
	void FireEvents();
	void EnsureBolts(FVector2f Size);

	static float Flicker(float LocalT);
	float SkyLight() const;

	TSharedPtr<FBlyskuchUIAssets> A;
	TWeakObjectPtr<ABlyskuchMenuController> Owner;
	FSimpleDelegate OnFinished;

	float Time = 0.f;
	bool bFinished = false;
	bool bStarted = false;   // the film (or the fallback) is running
	bool bVideo = false;
	float WaitTime = 0.f;
	FRandomStream Rng;
	TArray<FEvent> Events;
	TArray<FAmbientFlash> Flashes;
	FRainField Rain;

	FVector2f BoltsBuiltFor = FVector2f::ZeroVector;
	FLightningBolt StrikeBolt;
	FLightningBolt TitleBolt;
	TArray<FLightningBolt> Arcs;
	float ArcTimer = 0.f;
};
