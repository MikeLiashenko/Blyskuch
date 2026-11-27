#include "UI/SBlyskuchFrontEnd.h"

#include "Framework/Application/SlateApplication.h"
#include "Menu/BlyskuchMenuController.h"
#include "UI/SBlyskuchIntro.h"
#include "UI/SBlyskuchMainMenu.h"

void SBlyskuchFrontEnd::Construct(const FArguments& InArgs)
{
	Assets = InArgs._Assets;
	Owner = InArgs._Owner;

	if (InArgs._SkipIntro)
	{
		ShowMenu();
		return;
	}

	ChildSlot
	[
		SAssignNew(Intro, SBlyskuchIntro)
		.Assets(Assets)
		.Owner(Owner)
		.OnFinished(FSimpleDelegate::CreateSP(this, &SBlyskuchFrontEnd::RequestMenu))
	];
}

void SBlyskuchFrontEnd::RequestMenu()
{
	// Called from inside the intro's Tick: swap on the next frame so the intro is not
	// destroyed while it is still running.
	bMenuRequested = true;
}

void SBlyskuchFrontEnd::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (bMenuRequested)
	{
		bMenuRequested = false;
		ShowMenu();
	}
}

void SBlyskuchFrontEnd::ShowMenu()
{
	if (Menu.IsValid())
	{
		return;
	}
	ChildSlot
	[
		SAssignNew(Menu, SBlyskuchMainMenu)
		.Assets(Assets)
		.Owner(Owner)
	];
	Intro.Reset();

	if (Owner.IsValid())
	{
		Owner->SetMenuCursorVisible(true);
		Owner->SetRainVolume(0.3f, 2.0f);
		Owner->SetMusicVolume(0.8f, 2.0f);
	}
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication::Get().SetAllUserFocus(Menu, EFocusCause::SetDirectly);
	}
}

TSharedPtr<SWidget> SBlyskuchFrontEnd::GetFocusTarget() const
{
	if (Menu.IsValid())
	{
		return Menu;
	}
	return Intro;
}
