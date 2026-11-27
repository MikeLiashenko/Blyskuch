#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "UI/BlyskuchPaint.h"

class ABlyskuchMenuController;
class SBlyskuchIntro;
class SBlyskuchMainMenu;

/** Root of the front end: plays the intro, then swaps in the main menu. */
class SBlyskuchFrontEnd : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SBlyskuchFrontEnd) {}
		SLATE_ARGUMENT(TSharedPtr<FBlyskuchUIAssets>, Assets)
		SLATE_ARGUMENT(TWeakObjectPtr<ABlyskuchMenuController>, Owner)
		SLATE_ARGUMENT(bool, SkipIntro)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

	void ShowMenu();
	void RequestMenu();
	virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override;
	TSharedPtr<SWidget> GetFocusTarget() const;

	// Hooks for automated screenshots.
	TSharedPtr<SBlyskuchMainMenu> GetMenu() const { return Menu; }

private:
	TSharedPtr<FBlyskuchUIAssets> Assets;
	TWeakObjectPtr<ABlyskuchMenuController> Owner;
	TSharedPtr<SBlyskuchIntro> Intro;
	TSharedPtr<SBlyskuchMainMenu> Menu;
	bool bMenuRequested = false;
};
