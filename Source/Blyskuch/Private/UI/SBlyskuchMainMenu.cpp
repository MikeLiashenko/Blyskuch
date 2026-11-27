#include "UI/SBlyskuchMainMenu.h"
#include "UI/SBlyskuchLoading.h"

#include "Framework/Application/SlateApplication.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"

#define LOCTEXT_NAMESPACE "BlyskuchMenu"

using namespace BlyskuchPaint;

namespace
{
	const FLinearColor Volt(1.f, 0.78f, 0.15f);
	const FLinearColor Cyan(0.25f, 0.75f, 1.f);
	const FLinearColor Violet(0.72f, 0.42f, 1.f);

	float CardFlicker(float T)
	{
		if (T < 0.f || T > 1.3f)
		{
			return 0.f;
		}
		return FMath::Max3(Pulse(T, 0.f, 1.f, 0.06f), Pulse(T, 0.12f, 0.7f, 0.05f), Pulse(T, 0.26f, 0.9f, 0.13f));
	}
}

void SBlyskuchMainMenu::Construct(const FArguments& InArgs)
{
	A = InArgs._Assets;
	Owner = InArgs._Owner;
	Rng.Initialize(FMath::Rand());

	Tabs.Add({
		LOCTEXT("TabLobby", "LOBBY"),
		LOCTEXT("LobbyTitle", "CHASER HQ"),
		LOCTEXT("LobbyText", "Gather your crew at the Ash Mountains weather station and gear up."),
		LOCTEXT("LobbyFooter", "Your base, your gear, your crew. Every chase starts here."),
		Cyan, { FBlyskuchUIAssets::ArtLobby, FBlyskuchUIAssets::ArtMap }, FVector2f(0.55f, 0.5f) });
	Tabs.Add({
		LOCTEXT("TabStory", "STORY"),
		LOCTEXT("StoryTitle", "START STORY"),
		LOCTEXT("StoryText", "The first supercell of the season is already spinning up over Storm Ridge."),
		LOCTEXT("StoryFooter", "Become the best storm chaser on Blyskuch Island."),
		Volt, { FBlyskuchUIAssets::ArtStory }, FVector2f(0.5f, 0.5f) });
	Tabs.Add({
		LOCTEXT("TabMultiplayer", "MULTIPLAYER"),
		LOCTEXT("MpTitle", "ONLINE CHASE"),
		LOCTEXT("MpText", "Chase storms with your friends all over the island."),
		LOCTEXT("MpFooter", "Compete, team up and catch lightning online."),
		Violet, { FBlyskuchUIAssets::ArtMultiplayer }, FVector2f(0.5f, 0.6f) });
}

void SBlyskuchMainMenu::Play(EBlyskuchSfx Sfx, float Volume, float Pitch)
{
	if (Owner.IsValid())
	{
		Owner->PlaySfx(Sfx, Volume, Pitch);
	}
}

void SBlyskuchMainMenu::SelectTab(int32 Index, bool bPlaySound)
{
	Index = (Index % Tabs.Num() + Tabs.Num()) % Tabs.Num();
	if (Index == Current)
	{
		return;
	}
	Previous = Current;
	Current = Index;
	SwitchTime = Time;
	if (bPlaySound)
	{
		Play(EBlyskuchSfx::UITab, 0.8f);
	}
}

void SBlyskuchMainMenu::ActivateCurrent()
{
	Play(EBlyskuchSfx::UISelect, 0.9f);
	if (Current == 1)
	{
		// Story: fade out and load the island.
		if (LaunchTime < 0.f)
		{
			LaunchTime = Time;
			if (Owner.IsValid())
			{
				Owner->SetMusicVolume(0.f, 0.8f);
				Owner->SetRainVolume(0.f, 0.8f);
			}
		}
		return;
	}
	Modal = EModal::ComingSoon;
	ModalTime = 0.f;
	bModalClosing = false;
}

void SBlyskuchMainMenu::OpenQuitPrompt()
{
	Play(EBlyskuchSfx::UIBack, 0.8f);
	Modal = EModal::Quit;
	ModalTime = 0.f;
	bModalClosing = false;
}

void SBlyskuchMainMenu::CloseModal()
{
	if (Modal != EModal::None && !bModalClosing)
	{
		Play(EBlyskuchSfx::UIBack, 0.7f);
		bModalClosing = true;
		ModalTime = 0.f;
	}
}

void SBlyskuchMainMenu::HandleBack()
{
	if (Modal != EModal::None)
	{
		CloseModal();
	}
	else
	{
		OpenQuitPrompt();
	}
}

void SBlyskuchMainMenu::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	const float Dt = FMath::Min(InDeltaTime, 0.1f);
	Time += Dt;
	ModalTime += Dt;
	if (LaunchTime >= 0.f && !bLaunched && Time - LaunchTime > 0.75f)
	{
		bLaunched = true;
		if (Owner.IsValid())
		{
			Owner->OpenIsland();
		}
	}
	if (bModalClosing && ModalTime > 0.18f)
	{
		Modal = EModal::None;
		bModalClosing = false;
	}

	// Highlight slides to the selected tab.
	TabSlide = FMath::FInterpTo(TabSlide, float(Current), Dt, 14.f);

	if (CardRect.Size.X > 0.f)
	{
		Rain.Tick(Dt, CardRect.Size, Rng, 170);
		if (Time > NextCardFlash && Modal == EModal::None)
		{
			const float S = CardRect.Size.Y / 832.f;
			const FVector2f Start(CardRect.Pos.X + CardRect.Size.X * Rng.FRandRange(0.4f, 0.95f), CardRect.Pos.Y - 10.f);
			const FVector2f End(Start.X + CardRect.Size.X * Rng.FRandRange(-0.08f, 0.08f), CardRect.Pos.Y + CardRect.Size.Y * Rng.FRandRange(0.4f, 0.7f));
			CardBolt.Generate(Rng, Start, End, 0.17f, 7, 5, 1.1f * S);
			CardFlashStart = Time;
			NextCardFlash = Time + Rng.FRandRange(8.f, 15.f);
			PendingThunder = Time + Rng.FRandRange(0.5f, 1.3f);
		}
	}
	if (PendingThunder > 0.f && Time >= PendingThunder)
	{
		PendingThunder = -1.f;
		Play(Rng.FRand() < 0.5f ? EBlyskuchSfx::ThunderDistant1 : EBlyskuchSfx::ThunderDistant2, 0.32f, Rng.FRandRange(0.9f, 1.15f));
	}
}

// ------------------------------------------------------------------------------------------- input
FReply SBlyskuchMainMenu::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (LaunchTime >= 0.f)
	{
		return FReply::Handled();
	}
	const FKey K = InKeyEvent.GetKey();
	bGamepad = K.IsGamepadKey();

	const bool bConfirm = K == EKeys::Enter || K == EKeys::SpaceBar || K == EKeys::Gamepad_FaceButton_Bottom;
	const bool bBack = K == EKeys::Escape || K == EKeys::BackSpace || K == EKeys::Gamepad_FaceButton_Right;

	if (Modal != EModal::None)
	{
		if (bConfirm)
		{
			if (Modal == EModal::Quit)
			{
				Play(EBlyskuchSfx::UISelect);
				if (Owner.IsValid())
				{
					Owner->QuitToDesktop();
				}
			}
			else
			{
				CloseModal();
			}
		}
		else if (bBack)
		{
			CloseModal();
		}
		return FReply::Handled();
	}

	if (K == EKeys::Q || K == EKeys::Left || K == EKeys::A || K == EKeys::Gamepad_LeftShoulder || K == EKeys::Gamepad_DPad_Left || K == EKeys::Gamepad_LeftStick_Left)
	{
		SelectTab(Current - 1);
	}
	else if (K == EKeys::E || K == EKeys::Right || K == EKeys::D || K == EKeys::Gamepad_RightShoulder || K == EKeys::Gamepad_DPad_Right || K == EKeys::Gamepad_LeftStick_Right)
	{
		SelectTab(Current + 1);
	}
	else if (bConfirm)
	{
		ActivateCurrent();
	}
	else if (bBack || K == EKeys::Gamepad_Special_Right)
	{
		HandleBack();
	}
	else
	{
		return FReply::Unhandled();
	}
	return FReply::Handled();
}

FReply SBlyskuchMainMenu::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	const FVector2f P = FVector2f(MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()));
	if (!MouseEvent.GetCursorDelta().IsNearlyZero())
	{
		bGamepad = false;
	}

	if (Modal != EModal::None)
	{
		const int32 OldHint = HoverHint;
		HoverHint = ModalButtons[0].Contains(P) ? 0 : (ModalButtons[1].Contains(P) ? 1 : -1);
		if (HoverHint >= 0 && HoverHint != OldHint)
		{
			Play(EBlyskuchSfx::UIHover, 0.5f);
		}
		return FReply::Handled();
	}

	int32 NewTab = -1;
	for (int32 i = 0; i < Tabs.Num(); ++i)
	{
		if (TabRects[i].Contains(P))
		{
			NewTab = i;
		}
	}
	if (NewTab != HoverTab && NewTab >= 0 && NewTab != Current)
	{
		Play(EBlyskuchSfx::UIHover, 0.5f);
	}
	HoverTab = NewTab;

	const bool bNewCard = CardRect.Contains(P);
	if (bNewCard && !bHoverCard)
	{
		Play(EBlyskuchSfx::UIHover, 0.35f, 0.8f);
	}
	bHoverCard = bNewCard;

	int32 NewHint = -1;
	for (int32 i = 0; i < 2; ++i)
	{
		if (HintRects[i].Contains(P))
		{
			NewHint = i;
		}
	}
	if (NewHint != HoverHint && NewHint >= 0)
	{
		Play(EBlyskuchSfx::UIHover, 0.5f);
	}
	HoverHint = NewHint;
	return FReply::Handled();
}

void SBlyskuchMainMenu::OnMouseLeave(const FPointerEvent& MouseEvent)
{
	HoverTab = -1;
	bHoverCard = false;
	HoverHint = -1;
}

FReply SBlyskuchMainMenu::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (LaunchTime >= 0.f)
	{
		return FReply::Handled();
	}
	FReply Reply = FReply::Handled().SetUserFocus(AsShared(), EFocusCause::Mouse);
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton)
	{
		if (MouseEvent.GetEffectingButton() == EKeys::RightMouseButton)
		{
			HandleBack();
		}
		return Reply;
	}
	bGamepad = false;
	const FVector2f P = FVector2f(MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()));

	if (Modal != EModal::None)
	{
		if (ModalButtons[0].Contains(P))
		{
			if (Modal == EModal::Quit)
			{
				Play(EBlyskuchSfx::UISelect);
				if (Owner.IsValid())
				{
					Owner->QuitToDesktop();
				}
			}
			else
			{
				CloseModal();
			}
		}
		else if (ModalButtons[1].Contains(P))
		{
			CloseModal();
		}
		return Reply;
	}

	for (int32 i = 0; i < Tabs.Num(); ++i)
	{
		if (TabRects[i].Contains(P))
		{
			SelectTab(i);
			return Reply;
		}
	}
	if (HintRects[int32(EHint::Back)].Contains(P))
	{
		OpenQuitPrompt();
	}
	else if (HintRects[int32(EHint::Select)].Contains(P) || CardRect.Contains(P))
	{
		ActivateCurrent();
	}
	return Reply;
}

// ------------------------------------------------------------------------------------------- paint
FString SBlyskuchMainMenu::KeyLabel(EHint Hint) const
{
	if (bGamepad)
	{
		return Hint == EHint::Back ? TEXT("B") : TEXT("A");
	}
	return Hint == EHint::Back ? TEXT("Esc") : TEXT("Enter");
}

FVector2f SBlyskuchMainMenu::PaintKeyChip(FCtx& C, const FString& Key, FVector2f Pos, float S, float Alpha, const FLinearColor& KeyColor) const
{
	const FSlateFontInfo F = Font("Bold", 12.f * S);
	const FVector2f TS = Measure(Key, F);
	const FVector2f Size(FMath::Max(28.f * S, TS.X + 16.f * S), 28.f * S);
	Box(C, Pos, Size, FLinearColor(0.2f, 0.2f, 0.23f, Alpha), RoundedBrush());
	Text(C, Key, F, Pos + (Size - TS) * 0.5f, KeyColor.CopyWithNewOpacity(Alpha));
	return Size;
}

void SBlyskuchMainMenu::PaintTabs(FCtx& C, FVector2f Size, float S, float Appear) const
{
	const float MX = Size.X * 0.05f;
	const float Y = 54.f * S - (1.f - Appear) * 14.f * S;
	const float H = 40.f * S;
	const FSlateFontInfo TabFont = Font("Regular", 19.f * S);

	float X = MX;
	const FLinearColor ChipKey(0.8f, 0.8f, 0.82f);
	X += PaintKeyChip(C, bGamepad ? TEXT("LB") : TEXT("Q"), FVector2f(X, Y + (H - 28.f * S) * 0.5f), S, Appear, ChipKey).X + 20.f * S;

	// Lay out first so the highlight can be drawn under the labels.
	for (int32 i = 0; i < Tabs.Num(); ++i)
	{
		const FVector2f TS = Measure(Tabs[i].Name.ToString(), TabFont);
		TabRects[i].Pos = FVector2f(X, Y);
		TabRects[i].Size = FVector2f(TS.X + 44.f * S, H);
		X += TabRects[i].Size.X + 4.f * S;
	}

	// Sliding white highlight.
	const int32 I0 = FMath::Clamp(FMath::FloorToInt(TabSlide), 0, Tabs.Num() - 1);
	const int32 I1 = FMath::Clamp(I0 + 1, 0, Tabs.Num() - 1);
	const float F = FMath::Clamp(TabSlide - I0, 0.f, 1.f);
	const FVector2f HPos = FMath::Lerp(TabRects[I0].Pos, TabRects[I1].Pos, F);
	const FVector2f HSize = FMath::Lerp(TabRects[I0].Size, TabRects[I1].Size, F);
	Box(C, HPos, HSize, FLinearColor(1, 1, 1, Appear));

	for (int32 i = 0; i < Tabs.Num(); ++i)
	{
		const FRectF& R = TabRects[i];
		const FString Name = Tabs[i].Name.ToString();
		const FVector2f TS = Measure(Name, TabFont);
		// Label is black where the highlight covers it, white elsewhere.
		const float Cover = FMath::Clamp(1.f - FMath::Abs(TabSlide - i), 0.f, 1.f);
		FLinearColor Col = FMath::Lerp(FLinearColor(0.92f, 0.92f, 0.92f), FLinearColor::Black, Cover);
		if (i == HoverTab && i != Current)
		{
			Box(C, R.Pos, R.Size, FLinearColor(1, 1, 1, 0.12f * Appear));
			Col = FLinearColor::White;
		}
		Text(C, Name, TabFont, R.Pos + (R.Size - TS) * 0.5f, Col.CopyWithNewOpacity(Appear));
	}

	X += 16.f * S;
	PaintKeyChip(C, bGamepad ? TEXT("RB") : TEXT("E"), FVector2f(X, Y + (H - 28.f * S) * 0.5f), S, Appear, ChipKey);
}

void SBlyskuchMainMenu::PaintCardArt(FCtx& C, int32 TabIndex, const FRectF& Card, float Alpha) const
{
	if (Alpha <= 0.002f)
	{
		return;
	}
	const FTab& Tab = Tabs[TabIndex];
	const float Period = 9.f;
	const int32 Num = Tab.Arts.Num();
	const int32 Cycle = FMath::FloorToInt(Time / Period);
	const float Phase = Time - Cycle * Period;

	auto DrawArt = [&](int32 ArtSlot, float A0, float Seed)
	{
		const FSlateBrush& Brush = A->Art[Tab.Arts[ArtSlot]];
		const float Zoom = 1.06f + 0.035f * FMath::Sin(Time * 0.11f + Seed);
		const FVector2f Focus = Tab.Focus + FVector2f(0.04f * FMath::Sin(Time * 0.07f + Seed), 0.02f * FMath::Cos(Time * 0.05f + Seed));
		Cover(C, Brush, Card.Pos, Card.Size, Zoom, Focus, FLinearColor(1, 1, 1, A0));
	};

	const int32 Cur = Cycle % Num;
	DrawArt(Cur, Alpha, float(Cur));
	if (Num > 1)
	{
		const float Blend = Smooth(Period - 1.4f, Period, Phase);
		DrawArt((Cur + 1) % Num, Alpha * Blend, float((Cur + 1) % Num));
	}
}

void SBlyskuchMainMenu::PaintCard(FCtx& C, FVector2f Size, float S, float Appear) const
{
	const float MX = Size.X * 0.05f;
	CardRect.Pos = FVector2f(MX, 124.f * S);
	CardRect.Size = FVector2f(Size.X - 2.f * MX, 832.f * S);
	const FRectF& Card = CardRect;
	const FTab& Tab = Tabs[Current];

	C.Out.PushClip(FSlateClippingZone(C.Geo.ToPaintGeometry(Card.Size, FSlateLayoutTransform(Card.Pos))));

	Box(C, Card.Pos, Card.Size, FLinearColor(0.02f, 0.02f, 0.03f, Appear));
	const float Switch = Smooth(SwitchTime, SwitchTime + 0.45f, Time);
	if (Switch < 1.f)
	{
		PaintCardArt(C, Previous, Card, Appear);
	}
	PaintCardArt(C, Current, Card, Appear * Switch);

	// Ambient lightning over the art.
	const float Fl = CardFlicker(Time - CardFlashStart);
	if (Fl > 0.f)
	{
		Box(C, Card.Pos, Card.Size, FLinearColor(0.8f, 0.82f, 1.f, 0.14f * Fl * Appear));
		CardBolt.Paint(C, A->Glow, Smooth(0.f, 0.06f, Time - CardFlashStart), Fl * Appear, FLinearColor(0.7f, 0.7f, 1.f), S);
	}
	Rain.Paint(C, Card.Pos, 0.45f * Appear);

	// Readability: soft dark pool behind the logo, gradient at the bottom.
	const FVector2f LogoCenter(Card.Pos.X + Card.Size.X * 0.27f, Card.Pos.Y + Card.Size.Y * 0.38f);
	Glow(C, A->Glow, LogoCenter, Card.Size.X * 0.36f, FLinearColor(0, 0, 0, 0.6f * Appear));
	const float GradH = Card.Size.Y * 0.5f;
	Box(C, FVector2f(Card.Pos.X, Card.Pos.Y + Card.Size.Y - GradH), FVector2f(Card.Size.X, GradH), FLinearColor(0, 0, 0, 0.92f * Appear), &A->GradientDown);

	// Game logo + mode badge.
	const float LogoW = Card.Size.X * 0.42f;
	const float LogoH = LogoW * A->GameLogo.ImageSize.Y / FMath::Max(1.f, (float)A->GameLogo.ImageSize.X);
	Image(C, A->GameLogo, LogoCenter, LogoW, FLinearColor(1, 1, 1, Appear));

	const float E = EaseOutCubic((Time - SwitchTime) / 0.5f);
	{
		const FSlateFontInfo BF = Font("Black", 26.f * S, 120);
		const FString Badge = Tab.Name.ToString();
		const FVector2f TS = Measure(Badge, BF);
		const FVector2f BSize(TS.X + 34.f * S, TS.Y + 6.f * S);
		const FVector2f BPos(LogoCenter.X - BSize.X * 0.5f, LogoCenter.Y + LogoH * 0.3f + (1.f - E) * 10.f * S);
		Box(C, BPos + FVector2f(5.f * S, 5.f * S), BSize, FLinearColor(0, 0, 0, 0.6f * Appear * E));
		Box(C, BPos, BSize, Tab.Accent.CopyWithNewOpacity(Appear * E));
		Text(C, Badge, BF, BPos + (BSize - TS) * 0.5f, FLinearColor(0.02f, 0.02f, 0.03f, Appear * E));
	}

	// Card title and description.
	const float SlideX = (1.f - E) * 30.f * S;
	Text(C, Tab.CardTitle.ToString(), Font("BoldCondensed", 34.f * S, 40),
		FVector2f(Card.Pos.X + 22.f * S + SlideX, Card.Pos.Y + Card.Size.Y - 112.f * S), FLinearColor(1, 1, 1, Appear * E), true);
	Text(C, Tab.CardText.ToString(), Font("Regular", 17.f * S),
		FVector2f(Card.Pos.X + 24.f * S + SlideX * 0.6f, Card.Pos.Y + Card.Size.Y - 52.f * S), FLinearColor(0.92f, 0.92f, 0.95f, Appear * E), true);

	C.Out.PopClip();

	// Hover frame.
	if (bHoverCard && Modal == EModal::None)
	{
		const float T = 3.f * S;
		const FLinearColor Col = Tab.Accent.CopyWithNewOpacity(0.9f * Appear);
		Box(C, Card.Pos - FVector2f(T), FVector2f(Card.Size.X + 2 * T, T), Col);
		Box(C, FVector2f(Card.Pos.X - T, Card.Pos.Y + Card.Size.Y), FVector2f(Card.Size.X + 2 * T, T), Col);
		Box(C, FVector2f(Card.Pos.X - T, Card.Pos.Y), FVector2f(T, Card.Size.Y), Col);
		Box(C, FVector2f(Card.Pos.X + Card.Size.X, Card.Pos.Y), FVector2f(T, Card.Size.Y), Col);
	}
}

void SBlyskuchMainMenu::PaintHints(FCtx& C, FVector2f Size, float S, float Appear) const
{
	const float MX = Size.X * 0.05f;
	const float CY = 982.f * S;
	const FSlateFontInfo HF = Font("Regular", 16.f * S);

	struct FItem { EHint Hint; FText Label; FLinearColor KeyColor; };
	const FItem Items[] = {
		{ EHint::Select, LOCTEXT("HintSelect", "Select"), bGamepad ? FLinearColor(0.4f, 0.85f, 0.3f) : FLinearColor::White },
		{ EHint::Back, LOCTEXT("HintQuit", "Quit"), bGamepad ? FLinearColor(0.95f, 0.32f, 0.25f) : FLinearColor::White },
	};

	float Right = Size.X - MX - 4.f * S;
	for (const FItem& It : Items)
	{
		const FString Key = KeyLabel(It.Hint);
		const FSlateFontInfo KF = Font("Bold", 12.f * S);
		const float ChipW = FMath::Max(28.f * S, Measure(Key, KF).X + 16.f * S);
		const FString Label = It.Label.ToString();
		const FVector2f LS = Measure(Label, HF);
		const float Left = Right - ChipW - 10.f * S - LS.X;
		FRectF& R = HintRects[int32(It.Hint)];
		R.Pos = FVector2f(Left - 8.f * S, CY - 18.f * S);
		R.Size = FVector2f(Right - Left + 16.f * S, 36.f * S);
		const bool bHover = HoverHint == int32(It.Hint) && Modal == EModal::None;
		if (bHover)
		{
			Box(C, R.Pos, R.Size, FLinearColor(1, 1, 1, 0.1f * Appear), RoundedBrush());
		}
		Text(C, Label, HF, FVector2f(Left, CY - LS.Y * 0.5f), FLinearColor(1, 1, 1, Appear));
		PaintKeyChip(C, Key, FVector2f(Right - ChipW, CY - 14.f * S), S, Appear, It.KeyColor);
		Right = Left - 34.f * S;
	}

	// Footer line under the card.
	Text(C, Tabs[Current].Footer.ToString(), Font("Regular", 18.f * S), FVector2f(MX, 1003.f * S), FLinearColor(1, 1, 1, Appear));
}

void SBlyskuchMainMenu::PaintModal(FCtx& C, FVector2f Size, float S) const
{
	if (Modal == EModal::None)
	{
		ModalButtons[0] = ModalButtons[1] = FRectF();
		return;
	}
	const float MA = bModalClosing ? 1.f - Smooth(0.f, 0.18f, ModalTime) : Smooth(0.f, 0.2f, ModalTime);
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0, 0, 0, 0.9f * MA));

	const float CX = Size.X * 0.5f;
	const float Y0 = Size.Y * 0.33f + (1.f - MA) * 12.f * S;
	const FVector2f TS = TextCentered(C, LOCTEXT("Alert", "WARNING").ToString(), Font("BoldCondensed", 58.f * S, 120), CX, Y0, Volt.CopyWithNewOpacity(MA), true);
	Box(C, FVector2f(CX - 160.f * S, Y0 + TS.Y + 8.f * S), FVector2f(320.f * S, 2.f * S), Volt.CopyWithNewOpacity(0.7f * MA));

	TArray<FString> Lines;
	if (Modal == EModal::Quit)
	{
		Lines.Add(LOCTEXT("QuitLine1", "Are you sure you want to quit Blyskuch?").ToString());
		Lines.Add(LOCTEXT("QuitLine2", "The storms will not wait.").ToString());
	}
	else
	{
		Lines.Add(FText::Format(LOCTEXT("SoonLine1", "{0} is still in development."), Tabs[Current].Name).ToString());
		Lines.Add(LOCTEXT("SoonLine2", "Keep an eye on the forecast. The storm is close.").ToString());
	}
	const FSlateFontInfo MF = Font("Regular", 21.f * S);
	float Y = Y0 + TS.Y + 34.f * S;
	for (int32 i = 0; i < Lines.Num(); ++i)
	{
		const FLinearColor Col = i == 0 ? FLinearColor(1, 1, 1, MA) : FLinearColor(0.7f, 0.72f, 0.78f, MA);
		Y += TextCentered(C, Lines[i], MF, CX, Y, Col).Y + 8.f * S;
	}

	// Buttons
	struct FBtn { FText Label; FString Key; FLinearColor KeyColor; };
	TArray<FBtn> Btns;
	if (Modal == EModal::Quit)
	{
		Btns.Add({ LOCTEXT("Yes", "Yes"), bGamepad ? TEXT("A") : TEXT("Enter"), bGamepad ? FLinearColor(0.4f, 0.85f, 0.3f) : FLinearColor::White });
		Btns.Add({ LOCTEXT("No", "No"), bGamepad ? TEXT("B") : TEXT("Esc"), bGamepad ? FLinearColor(0.95f, 0.32f, 0.25f) : FLinearColor::White });
	}
	else
	{
		Btns.Add({ LOCTEXT("Ok", "Got it"), bGamepad ? TEXT("A") : TEXT("Enter"), bGamepad ? FLinearColor(0.4f, 0.85f, 0.3f) : FLinearColor::White });
	}

	const FSlateFontInfo BF = Font("Regular", 18.f * S);
	const FSlateFontInfo KF = Font("Bold", 12.f * S);
	const float Gap = 40.f * S;
	TArray<float> Widths;
	float Total = 0.f;
	for (const FBtn& B : Btns)
	{
		const float W = Measure(B.Label.ToString(), BF).X + 10.f * S + FMath::Max(28.f * S, Measure(B.Key, KF).X + 16.f * S) + 24.f * S;
		Widths.Add(W);
		Total += W;
	}
	Total += Gap * (Btns.Num() - 1);
	float X = CX - Total * 0.5f;
	const float BY = Y + 40.f * S;
	ModalButtons[0] = ModalButtons[1] = FRectF();
	for (int32 i = 0; i < Btns.Num(); ++i)
	{
		FRectF& R = ModalButtons[i];
		R.Pos = FVector2f(X, BY);
		R.Size = FVector2f(Widths[i], 44.f * S);
		const bool bHover = HoverHint == i;
		Box(C, R.Pos, R.Size, FLinearColor(1, 1, 1, (bHover ? 0.16f : 0.07f) * MA), RoundedBrush());
		const FString Label = Btns[i].Label.ToString();
		const FVector2f LS = Measure(Label, BF);
		Text(C, Label, BF, FVector2f(X + 12.f * S, BY + (R.Size.Y - LS.Y) * 0.5f), FLinearColor(1, 1, 1, MA));
		PaintKeyChip(C, Btns[i].Key, FVector2f(X + 12.f * S + LS.X + 10.f * S, BY + 8.f * S), S, MA, Btns[i].KeyColor);
		X += Widths[i] + Gap;
	}
}

int32 SBlyskuchMainMenu::OnPaint(const FPaintArgs& Args, const FGeometry& Geo, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& Out, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FCtx C{ Geo, Out, LayerId };
	const FVector2f Size = FVector2f(Geo.GetLocalSize());
	const float S = Size.Y / 1080.f;
	const float Appear = Smooth(0.1f, 1.0f, Time);

	Box(C, FVector2f::ZeroVector, Size, FLinearColor::Black);
	PaintTabs(C, Size, S, Appear);
	PaintCard(C, Size, S, Appear);
	PaintHints(C, Size, S, Smooth(0.4f, 1.2f, Time));
	PaintModal(C, Size, S);
	if (LaunchTime >= 0.f)
	{
		// Loading the island: the illustrated loading screen fades in (the movie player carries it on).
		const float F = Smooth(0.f, 0.6f, Time - LaunchTime);
		if (A->LoadingArt.IsValid())
		{
			SBlyskuchLoading::Paint(C, Size, *A->LoadingArt, Time - LaunchTime, F);
		}
		else
		{
			Box(C, FVector2f::ZeroVector, Size, FLinearColor(0, 0, 0, F));
		}
	}
	return C.Layer;
}

#undef LOCTEXT_NAMESPACE
