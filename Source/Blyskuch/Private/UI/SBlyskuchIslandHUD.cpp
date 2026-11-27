#include "UI/SBlyskuchIslandHUD.h"

#include "Island/BlyskuchIslandController.h"
#include "UI/SBlyskuchLoading.h"
#include "Island/BlyskuchFlyPawn.h"
#include "Weather/BlyskuchWeather.h"
#include "Vehicle/BlyskuchCar.h"
#include "World/BlyskuchRoadGraph.h"

#include "Engine/Texture2D.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"

using namespace BlyskuchPaint;

namespace
{
	const FLinearColor Volt(1.f, 0.78f, 0.15f);
	const FLinearColor Cyan(0.25f, 0.75f, 1.f);
	const FLinearColor Panel(0.02f, 0.025f, 0.035f, 0.62f);
	const FLinearColor RouteCol(0.80f, 0.36f, 1.f);
	constexpr double WorldHalf = 3200000.0; // cm (T_WorldMap spans the 64 km map)
	constexpr float NearRadius = 120000.f;  // cm: "you are in <place>" radius

	const TCHAR* PauseLabels[] = { TEXT("RESUME"), TEXT("MAIN MENU"), TEXT("QUIT TO DESKTOP") };
	const TCHAR* ProductNames[] = { TEXT("WEATHER RADAR"), TEXT("SATELLITE · VISIBLE"), TEXT("SATELLITE · INFRARED"), TEXT("SURFACE ANALYSIS") };
	const TCHAR* ProductShort[] = { TEXT("Radar"), TEXT("Visible"), TEXT("Infrared"), TEXT("Analysis") };
	const TCHAR* ScaleNames[] = { TEXT("Island · 64 km"), TEXT("Region · 640 km"), TEXT("Synoptic · 3200 km") };

	/** 16-point compass name of a bearing (deg from north, clockwise) */
	const TCHAR* Compass(float Bearing)
	{
		static const TCHAR* Names[] = { TEXT("N"), TEXT("NNE"), TEXT("NE"), TEXT("ENE"), TEXT("E"), TEXT("ESE"), TEXT("SE"), TEXT("SSE"),
			TEXT("S"), TEXT("SSW"), TEXT("SW"), TEXT("WSW"), TEXT("W"), TEXT("WNW"), TEXT("NW"), TEXT("NNW") };
		const int32 K = FMath::RoundToInt(FMath::Fmod(Bearing + 720.f, 360.f) / 22.5f) % 16;
		return Names[K];
	}
	/** bearing of a vector on the map (x east, y south) */
	float BearingOf(const FVector2D& V) { return FMath::RadiansToDegrees(FMath::Atan2(float(V.X), float(-V.Y))); }
}

void SBlyskuchIslandHUD::Construct(const FArguments& InArgs)
{
	Owner = InArgs._Owner;
	LoadingArt = InArgs._LoadingArt;
	if (UTexture2D* Tex = InArgs._MapTexture)
	{
		MapBrush.DrawAs = ESlateBrushDrawType::Image;
		MapBrush.SetResourceObject(Tex);
		MapBrush.ImageSize = FVector2f(2048, 2048);
		bHasMap = true;
	}
}

FVector SBlyskuchIslandHUD::MapToWorld(FVector2f P) const
{
	const FVector2f UV = MapU0 + (P - MapRect.Pos) / FMath::Max(MapRect.Size.X, 1.f) * MapCrop;
	return FVector(UV.X * 2.0 * WorldHalf - WorldHalf, UV.Y * 2.0 * WorldHalf - WorldHalf, 0.0);
}

FVector2f SBlyskuchIslandHUD::WorldToUV(const FVector& W)
{
	return FVector2f(float((W.X + WorldHalf) / (2.0 * WorldHalf)), float((W.Y + WorldHalf) / (2.0 * WorldHalf)));
}

void SBlyskuchIslandHUD::ShowMap()
{
	Overlay = EOverlay::Map;
	OverlayTime = 0.f;
	HoverPlace = -1;
}

void SBlyskuchIslandHUD::ShowPause()
{
	Overlay = EOverlay::Pause;
	OverlayTime = 0.f;
	PauseIndex = 0;
}

void SBlyskuchIslandHUD::HideOverlays()
{
	Overlay = EOverlay::None;
	ApplyWeatherView();
}

void SBlyskuchIslandHUD::ShowWeather(int32 Product, int32 Scale)
{
	Overlay = EOverlay::Weather;
	OverlayTime = 0.f;
	WProduct = FMath::Clamp(Product, 0, int32(EBlyskuchProduct::Count) - 1);
	if (Scale >= 0) WScale = FMath::Clamp(Scale, 0, 2);
	ApplyWeatherView();
}

void SBlyskuchIslandHUD::ApplyWeatherView()
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (ABlyskuchWeather* W = PC ? PC->GetWeather() : nullptr)
	{
		W->SetProductView(EBlyskuchProduct(WProduct), WScale, Overlay == EOverlay::Weather);
	}
}

void SBlyskuchIslandHUD::OnTeleported(const FString& PlaceName)
{
	TeleportFlash = Time;
}

void SBlyskuchIslandHUD::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	const float Dt = FMath::Min(InDeltaTime, 0.1f);
	Time += Dt;
	OverlayTime += Dt;

	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC || !PC->GetPawn())
	{
		return;
	}
	float Dist = 0.f;
	const int32 Near = PC->GetNearestPlace(PC->GetPlayerLocation(), Dist);
	FString Area, Sub;
	if (Near != INDEX_NONE && Dist < NearRadius)
	{
		Area = PC->GetPlaces()[Near].Name;
		Sub = TEXT("BLYSKUCH ISLAND");
	}
	else
	{
		Area = TEXT("Blyskuch Island");
		Sub = Near != INDEX_NONE ? FString::Printf(TEXT("Nearest: %s · %.1f km"), *PC->GetPlaces()[Near].Name, Dist / 100000.f) : FString();
	}
	if (Area != CurrentArea)
	{
		CurrentArea = Area;
		AreaChangeTime = Time;
	}
	CurrentSub = Sub;
}

// ------------------------------------------------------------------------------------------ input
FReply SBlyskuchIslandHUD::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC || Overlay == EOverlay::None)
	{
		return FReply::Unhandled();
	}
	const FKey K = InKeyEvent.GetKey();
	const bool bBack = K == EKeys::Escape || K == EKeys::Gamepad_FaceButton_Right || K == EKeys::Gamepad_Special_Right;
	if (Overlay == EOverlay::Weather)
	{
		ABlyskuchWeather* W = PC->GetWeather();
		if (bBack || K == EKeys::R || K == EKeys::G)
		{
			PC->PlayUISound(3, 0.7f);
			PC->CloseOverlays();
			return FReply::Handled();
		}
		const FKey Digits[] = { EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four };
		for (int32 i = 0; i < 4; ++i)
		{
			if (K == Digits[i] && WProduct != i)
			{
				WProduct = i;
				PC->PlayUISound(0, 0.5f);
				ApplyWeatherView();
			}
		}
		if (K == EKeys::Tab || K == EKeys::Gamepad_FaceButton_Top)
		{
			WProduct = (WProduct + 1) % 4;
			PC->PlayUISound(0, 0.5f);
			ApplyWeatherView();
		}
		// E / + shows a bigger area, Q / - zooms in
		const int32 Zoom = (K == EKeys::E || K == EKeys::Equals || K == EKeys::Add || K == EKeys::Gamepad_RightShoulder) ? 1
			: (K == EKeys::Q || K == EKeys::Hyphen || K == EKeys::Subtract || K == EKeys::Gamepad_LeftShoulder) ? -1 : 0;
		if (Zoom != 0)
		{
			const int32 NewScale = FMath::Clamp(WScale + Zoom, 0, 2);
			if (NewScale != WScale)
			{
				WScale = NewScale;
				PC->PlayUISound(0, 0.5f);
				ApplyWeatherView();
			}
		}
		if (W && (K == EKeys::SpaceBar || K == EKeys::Gamepad_FaceButton_Bottom))
		{
			W->ToggleProductLoop();
			PC->PlayUISound(2, 0.6f);
		}
		if (W && (K == EKeys::RightBracket || K == EKeys::LeftBracket))
		{
			W->StepTimeScale(K == EKeys::RightBracket ? 1 : -1);
			PC->PlayUISound(0, 0.5f);
		}
		return FReply::Handled();
	}
	if (Overlay == EOverlay::Map)
	{
		if (bBack || K == EKeys::M || K == EKeys::Gamepad_Special_Left)
		{
			PC->PlayUISound(3, 0.7f);
			PC->CloseOverlays();
			return FReply::Handled();
		}
		const bool bFly = PC->GetPlayMode() == EBlyskuchPlayMode::Fly;
		const FKey Digits[] = { EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six, EKeys::Seven, EKeys::Eight, EKeys::Nine };
		for (int32 i = 0; i < 9; ++i)
		{
			if (K == Digits[i])
			{
				PC->PlayUISound(2, 0.8f);
				PC->CloseOverlays();
				if (bFly) PC->TeleportToPlace(i); else PC->SetRouteToPlace(i);
				return FReply::Handled();
			}
		}
		if ((K == EKeys::F || K == EKeys::Gamepad_FaceButton_Top) && HoverPlace >= 0)
		{
			// fast travel
			const int32 Target = HoverPlace;
			PC->PlayUISound(2, 0.8f);
			PC->CloseOverlays();
			PC->TeleportToPlace(Target);
			return FReply::Handled();
		}
		if (K == EKeys::Delete || K == EKeys::BackSpace || K == EKeys::Gamepad_FaceButton_Left)
		{
			PC->ClearRoute();
			PC->PlayUISound(3, 0.6f);
			return FReply::Handled();
		}
		const int32 Num = PC->GetPlaces().Num();
		if (K == EKeys::Down || K == EKeys::S || K == EKeys::Gamepad_DPad_Down)
		{
			HoverPlace = (HoverPlace + 1) % Num;
			PC->PlayUISound(0, 0.5f);
			return FReply::Handled();
		}
		if (K == EKeys::Up || K == EKeys::W || K == EKeys::Gamepad_DPad_Up)
		{
			HoverPlace = (HoverPlace - 1 + Num) % Num;
			PC->PlayUISound(0, 0.5f);
			return FReply::Handled();
		}
		if ((K == EKeys::Enter || K == EKeys::SpaceBar || K == EKeys::Gamepad_FaceButton_Bottom) && HoverPlace >= 0)
		{
			const int32 Target = HoverPlace;
			PC->PlayUISound(2, 0.8f);
			PC->CloseOverlays();
			if (PC->GetPlayMode() == EBlyskuchPlayMode::Fly) PC->TeleportToPlace(Target); else PC->SetRouteToPlace(Target);
			return FReply::Handled();
		}
		return FReply::Handled();
	}
	// Pause
	if (bBack || K == EKeys::P)
	{
		PC->PlayUISound(3, 0.7f);
		PC->CloseOverlays();
		return FReply::Handled();
	}
	if (K == EKeys::Down || K == EKeys::S || K == EKeys::Gamepad_DPad_Down || K == EKeys::Gamepad_LeftStick_Down)
	{
		PauseIndex = (PauseIndex + 1) % 3;
		PC->PlayUISound(0, 0.5f);
	}
	else if (K == EKeys::Up || K == EKeys::W || K == EKeys::Gamepad_DPad_Up || K == EKeys::Gamepad_LeftStick_Up)
	{
		PauseIndex = (PauseIndex + 2) % 3;
		PC->PlayUISound(0, 0.5f);
	}
	else if (K == EKeys::Enter || K == EKeys::SpaceBar || K == EKeys::Gamepad_FaceButton_Bottom)
	{
		ActivatePause(PauseIndex);
	}
	return FReply::Handled();
}

void SBlyskuchIslandHUD::ActivatePause(int32 Index)
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC)
	{
		return;
	}
	PC->PlayUISound(2, 0.8f);
	switch (Index)
	{
	case 0: PC->CloseOverlays(); break;
	case 1: PC->ReturnToMainMenu(); break;
	default: PC->QuitGame(); break;
	}
}

FReply SBlyskuchIslandHUD::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (Overlay == EOverlay::None)
	{
		return FReply::Unhandled();
	}
	const FVector2f P = FVector2f(MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()));
	if (Overlay == EOverlay::Weather)
	{
		return FReply::Handled();
	}
	if (Overlay == EOverlay::Map)
	{
		int32 NewHover = -1;
		for (int32 i = 0; i < PlaceRects.Num(); ++i)
		{
			if (PlaceRects[i].Contains(P)) NewHover = i;
		}
		const float R = MapRect.Size.X * 0.018f;
		for (int32 i = 0; i < PlaceMarkers.Num(); ++i)
		{
			if (FVector2f::Distance(PlaceMarkers[i], P) < R) NewHover = i;
		}
		if (NewHover != HoverPlace && NewHover >= 0 && Owner.IsValid())
		{
			Owner->PlayUISound(0, 0.4f);
		}
		HoverPlace = NewHover;
	}
	else
	{
		int32 NewHover = -1;
		for (int32 i = 0; i < 3; ++i)
		{
			if (PauseButtons[i].Contains(P)) NewHover = i;
		}
		if (NewHover >= 0 && NewHover != PauseIndex && Owner.IsValid())
		{
			Owner->PlayUISound(0, 0.4f);
			PauseIndex = NewHover;
		}
		HoverPause = NewHover;
	}
	return FReply::Handled();
}

FReply SBlyskuchIslandHUD::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC || Overlay == EOverlay::None)
	{
		return FReply::Unhandled();
	}
	OnMouseMove(MyGeometry, MouseEvent);
	if (Overlay == EOverlay::Weather)
	{
		if (MouseEvent.GetEffectingButton() == EKeys::RightMouseButton)
		{
			PC->CloseOverlays();
		}
		else if (ABlyskuchWeather* W = PC->GetWeather())
		{
			W->ToggleProductLoop();
		}
		return FReply::Handled();
	}
	if (Overlay == EOverlay::Map)
	{
		const bool bFly = PC->GetPlayMode() == EBlyskuchPlayMode::Fly;
		const FVector2f P = FVector2f(MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()));
		if (MouseEvent.GetEffectingButton() == EKeys::RightMouseButton)
		{
			PC->CloseOverlays();
		}
		else if (HoverPlace >= 0)
		{
			const int32 Target = HoverPlace;
			PC->PlayUISound(2, 0.8f);
			PC->CloseOverlays();
			if (bFly) PC->TeleportToPlace(Target); else PC->SetRouteToPlace(Target);
		}
		else if (!bFly && MapRect.Contains(P))
		{
			// a waypoint anywhere on the map
			PC->PlayUISound(2, 0.8f);
			PC->SetRouteTo(MapToWorld(P), TEXT("Waypoint"));
		}
	}
	else if (HoverPause >= 0)
	{
		ActivatePause(HoverPause);
	}
	return FReply::Handled();
}

FReply SBlyskuchIslandHUD::OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (Overlay != EOverlay::Weather)
	{
		return FReply::Unhandled();
	}
	const int32 NewScale = FMath::Clamp(WScale + (MouseEvent.GetWheelDelta() < 0.f ? 1 : -1), 0, 2);
	if (NewScale != WScale)
	{
		WScale = NewScale;
		if (Owner.IsValid()) Owner->PlayUISound(0, 0.4f);
		ApplyWeatherView();
	}
	return FReply::Handled();
}

// ------------------------------------------------------------------------------------------ painting
FVector2f SBlyskuchIslandHUD::PaintKeyChip(FCtx& C, const FString& Key, FVector2f Pos, float S, float Alpha) const
{
	const FSlateFontInfo F = Font("Bold", 11.f * S);
	const FVector2f TS = Measure(Key, F);
	const FVector2f Sz(FMath::Max(26.f * S, TS.X + 14.f * S), 26.f * S);
	Box(C, Pos, Sz, FLinearColor(0.9f, 0.9f, 0.92f, 0.92f * Alpha), RoundedBrush());
	Text(C, Key, F, Pos + (Sz - TS) * 0.5f, FLinearColor(0.05f, 0.05f, 0.07f, Alpha));
	return Sz;
}

void SBlyskuchIslandHUD::PaintArrow(FCtx& C, FVector2f Center, float Yaw, float Sz, const FLinearColor& Color) const
{
	const float R = FMath::DegreesToRadians(Yaw);
	const FVector2f F(FMath::Cos(R), FMath::Sin(R));
	const FVector2f L(-F.Y, F.X);
	const FVector2f Tip = Center + F * Sz;
	const FVector2f A = Center - F * Sz * 0.6f + L * Sz * 0.65f;
	const FVector2f B = Center - F * Sz * 0.6f - L * Sz * 0.65f;
	const FVector2f M = Center - F * Sz * 0.25f;
	// filled look: several nested strokes
	for (float k = 1.f; k > 0.1f; k -= 0.18f)
	{
		const FVector2f a = M + (A - M) * k, b = M + (B - M) * k, t = M + (Tip - M) * k;
		Polyline(C, { t, a, M + (M - M), b, t }, Color, 2.4f);
	}
	Polyline(C, { Tip, A, M, B, Tip }, FLinearColor(0, 0, 0, 0.8f), 1.2f);
}

void SBlyskuchIslandHUD::PaintBanner(FCtx& C, FVector2f Size, float S) const
{
	const float T = Time - AreaChangeTime;
	// slides in when the area changes and fades away after a few seconds
	const float In = EaseOutCubic(T / 0.5f) * (1.f - Smooth(6.f, 7.5f, T));
	if (In <= 0.001f)
	{
		return;
	}
	const float X = 56.f * S;
	const float Y = 48.f * S;
	// accent bar
	Box(C, FVector2f(X, Y), FVector2f(5.f * S, 74.f * S * In), Volt);
	const FSlateFontInfo Small = Font("Bold", 13.f * S, 260);
	const FSlateFontInfo Big = Font("Black", 40.f * S);
	Text(C, CurrentSub.IsEmpty() ? FString(TEXT("BLYSKUCH ISLAND")) : CurrentSub, Small, FVector2f(X + 20.f * S, Y), FLinearColor(1, 1, 1, 0.75f * In), true);
	Text(C, CurrentArea.ToUpper(), Big, FVector2f(X + 18.f * S + (1.f - In) * 30.f * S, Y + 20.f * S), FLinearColor(1, 1, 1, In), true);
}

void SBlyskuchIslandHUD::PaintReadout(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	ABlyskuchFlyPawn* Pawn = PC ? PC->GetFlyPawn() : nullptr;
	if (!Pawn || PC->GetPlayMode() != EBlyskuchPlayMode::Fly)
	{
		return;
	}
	const FVector L = Pawn->GetActorLocation();
	const float Alt = L.Z / 100.f;
	const float Speed = Pawn->GetCurrentSpeed() * 0.036f; // cm/s -> km/h
	const float Cruise = Pawn->GetBaseSpeed() * 0.036f;
	FString Clock, Date;
	if (const ABlyskuchWeather* W = PC->GetWeather())
	{
		Clock = W->GetClockText();
		if (W->GetTimeScale() > 1.01f) Clock += FString::Printf(TEXT("  ×%.0f"), W->GetTimeScale());
		Date = W->GetDateText();
	}
	else
	{
		// no weather: sun elevation -> approximate local time for a tropical day (06:00 .. 18:00)
		const float Hours = 6.f + PC->GetSunPitch() / 90.f * 6.f;
		const int32 HH = FMath::Clamp(FMath::FloorToInt(Hours), 0, 23);
		const int32 MM = FMath::Clamp(FMath::FloorToInt((Hours - HH) * 60.f), 0, 59);
		Clock = FString::Printf(TEXT("%02d:%02d"), HH, MM);
		Date = FString::Printf(TEXT("Cruise %d km/h"), FMath::RoundToInt(Cruise));
	}

	struct FItem { const TCHAR* Label; FString Value; };
	const FItem Items[] = {
		{ TEXT("ALTITUDE"), FString::Printf(TEXT("%d m"), FMath::RoundToInt(Alt)) },
		{ TEXT("SPEED"), FString::Printf(TEXT("%d km/h"), FMath::RoundToInt(Speed)) },
		{ TEXT("TIME"), Clock },
		{ TEXT("DATE"), Date },
	};
	const FSlateFontInfo LF = Font("Bold", 11.f * S, 200);
	const FSlateFontInfo VF = Font("Bold", 22.f * S);
	float X = 56.f * S + 380.f * S;
	const float Y = Size.Y - 96.f * S;
	const float Widths[] = { 130.f * S, 150.f * S, 170.f * S, 250.f * S };
	Box(C, FVector2f(X - 16.f * S, Y - 14.f * S), FVector2f(Widths[0] + Widths[1] + Widths[2] + Widths[3] + 16.f * S, 74.f * S), Panel, RoundedBrush());
	for (int32 k = 0; k < 4; ++k)
	{
		Text(C, Items[k].Label, LF, FVector2f(X, Y), FLinearColor(1, 1, 1, 0.6f));
		Text(C, Items[k].Value, VF, FVector2f(X, Y + 18.f * S), FLinearColor::White);
		X += Widths[k];
	}
}

#include "UI/SBlyskuchIslandRadar.inl"

void SBlyskuchIslandHUD::PaintMap(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC)
	{
		return;
	}
	const float A = EaseOutCubic(OverlayTime / 0.3f);
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.01f, 0.015f, 0.025f, 0.88f * A));

	const float MS = FMath::Min(Size.Y * 0.86f, Size.X * 0.58f);
	const FVector2f Pos(Size.X * 0.06f, (Size.Y - MS) * 0.5f + (1.f - A) * 20.f * S);
	MapRect = { Pos, FVector2f(MS) };
	// The island occupies the middle of the texture; crop the empty ocean margins.
	const FVector2f C0(0.15f, 0.04f), C1(0.87f, 0.96f);
	const float Crop = FMath::Max(C1.X - C0.X, C1.Y - C0.Y);
	const FVector2f Mid = (C0 + C1) * 0.5f;
	const FVector2f U0 = Mid - FVector2f(Crop * 0.5f), U1 = Mid + FVector2f(Crop * 0.5f);
	auto ToScreen = [&](const FVector& W) { return Pos + (WorldToUV(W) - U0) / Crop * MS; };
	MapU0 = U0;
	MapCrop = Crop;

	Box(C, Pos - FVector2f(6.f * S), FVector2f(MS + 12.f * S), FLinearColor(1, 1, 1, 0.12f * A), RoundedBrush());
	if (bHasMap)
	{
		FSlateBrush B = MapBrush;
		B.SetUVRegion(FBox2f(U0, U1));
		FSlateDrawElement::MakeBox(C.Out, C.Next(), C.Geo.ToPaintGeometry(FVector2D(MS, MS), FSlateLayoutTransform(FVector2D(Pos))), &B,
			ESlateDrawEffect::None, FLinearColor(1, 1, 1, A));
	}
	const TArray<FBlyskuchPlace>& Places = PC->GetPlaces();
	PlaceMarkers.SetNum(Places.Num());
	const FSlateFontInfo MF = Font("Bold", 12.f * S);
	for (int32 i = 0; i < Places.Num(); ++i)
	{
		const FVector2f P = ToScreen(Places[i].Location);
		PlaceMarkers[i] = P;
		const bool bHot = i == HoverPlace;
		const float R = (bHot ? 9.f : 6.f) * S;
		Box(C, P - FVector2f(R + 2.f * S), FVector2f((R + 2.f * S) * 2.f), FLinearColor(0, 0, 0, 0.7f * A), RoundedBrush());
		Box(C, P - FVector2f(R), FVector2f(R * 2.f), (bHot ? FLinearColor::White : Volt).CopyWithNewOpacity(A), RoundedBrush());
		if (i < 9)
		{
			TextCentered(C, FString::FromInt(i + 1), Font("Black", 9.f * S), P.X, P.Y - 6.f * S, FLinearColor(0, 0, 0, A));
		}
		if (bHot || S > 0.9f)
		{
			Text(C, Places[i].Name, MF, P + FVector2f(R + 6.f * S, -9.f * S), FLinearColor(1, 1, 1, (bHot ? 1.f : 0.85f) * A), true);
		}
	}
	// the route, the car and the player
	const FBlyskuchRoute& R = PC->GetRoute();
	if (R.bActive && R.Points.Num() > 1)
	{
		TArray<FVector2f> Line;
		for (int32 i = FMath::Max(0, R.Progress - 1); i < R.Points.Num(); i += 2) Line.Add(ToScreen(R.Points[i]));
		Line.Add(ToScreen(R.Points.Last()));
		Polyline(C, Line, FLinearColor(0, 0, 0, 0.5f * A), 7.f * S);
		Polyline(C, Line, RouteCol.CopyWithNewOpacity(A), 4.f * S);
		const FVector2f D = ToScreen(R.Dest);
		Box(C, D - FVector2f(9.f * S), FVector2f(18.f * S), FLinearColor(0, 0, 0, 0.8f * A), RoundedBrush());
		Box(C, D - FVector2f(6.f * S), FVector2f(12.f * S), RouteCol.CopyWithNewOpacity(A), RoundedBrush());
	}
	if (const ABlyskuchCar* Car = PC->GetCar())
	{
		if (PC->GetPlayMode() != EBlyskuchPlayMode::Driving)
		{
			const FVector2f CP = ToScreen(Car->GetActorLocation());
			Box(C, CP - FVector2f(8.f * S, 5.f * S), FVector2f(16.f * S, 10.f * S), FLinearColor(0.3f, 0.7f, 1.f, A), RoundedBrush());
		}
	}
	if (PC->GetPawn())
	{
		PaintArrow(C, ToScreen(PC->GetPlayerLocation()), PC->GetPlayerYaw(), 16.f * S, Cyan.CopyWithNewOpacity(A));
	}

	// Right column: title + list.
	const float LX = Pos.X + MS + 60.f * S;
	float Y = Pos.Y;
	Text(C, TEXT("ISLAND MAP"), Font("Black", 40.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, A));
	Y += 56.f * S;
	Text(C, TEXT("Pick a place to set a route"), Font("Regular", 15.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.65f * A));
	Y += 40.f * S;
	PlaceRects.SetNum(Places.Num());
	const float Row = FMath::Min(34.f * S, (Pos.Y + MS - Y - 50.f * S) / Places.Num());
	const float RW = Size.X - LX - 60.f * S;
	const FSlateFontInfo LF = Font("Bold", FMath::Min(15.f * S, Row * 0.48f));
	for (int32 i = 0; i < Places.Num(); ++i)
	{
		const bool bHot = i == HoverPlace;
		PlaceRects[i] = { FVector2f(LX, Y), FVector2f(RW, Row - 3.f * S) };
		Box(C, PlaceRects[i].Pos, PlaceRects[i].Size, bHot ? FLinearColor(1, 1, 1, 0.95f * A) : FLinearColor(1, 1, 1, 0.06f * A), RoundedBrush());
		const FLinearColor TC = bHot ? FLinearColor(0.03f, 0.03f, 0.05f, A) : FLinearColor(1, 1, 1, 0.9f * A);
		const FString Num = i < 9 ? FString::FromInt(i + 1) : FString(TEXT("·"));
		const FVector2f TS = Measure(Places[i].Name, LF);
		Text(C, Num, LF, FVector2f(LX + 12.f * S, Y + (Row - 3.f * S - TS.Y) * 0.5f), bHot ? TC : Volt.CopyWithNewOpacity(A));
		Text(C, Places[i].Name, LF, FVector2f(LX + 42.f * S, Y + (Row - 3.f * S - TS.Y) * 0.5f), TC);
		Y += Row;
	}
	Text(C, PC->GetPlayMode() == EBlyskuchPlayMode::Fly ? FString(TEXT("Click / Enter · fly there      M / Esc · close"))
		: FString(TEXT("Click · set route      F · fast travel      Del · clear route      M / Esc · close")), Font("Bold", 12.f * S, 120), FVector2f(LX, Pos.Y + MS - 18.f * S), FLinearColor(1, 1, 1, 0.6f * A));
}

void SBlyskuchIslandHUD::PaintPause(FCtx& C, FVector2f Size, float S) const
{
	const float A = EaseOutCubic(OverlayTime / 0.25f);
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.0f, 0.0f, 0.01f, 0.72f * A));
	// left-side gradient panel
	Box(C, FVector2f::ZeroVector, FVector2f(Size.X * 0.42f, Size.Y), FLinearColor(0.01f, 0.012f, 0.02f, 0.65f * A));
	const float X = 120.f * S;
	float Y = Size.Y * 0.32f;
	Box(C, FVector2f(X, Y - 6.f * S), FVector2f(6.f * S, 64.f * S), Volt.CopyWithNewOpacity(A));
	Text(C, TEXT("PAUSED"), Font("Black", 56.f * S), FVector2f(X + 24.f * S, Y - 14.f * S), FLinearColor(1, 1, 1, A));
	Y += 70.f * S;
	Text(C, TEXT("Story · Blyskuch Island"), Font("Regular", 17.f * S), FVector2f(X + 26.f * S, Y), FLinearColor(1, 1, 1, 0.6f * A));
	Y += 70.f * S;
	const FSlateFontInfo BF = Font("Bold", 20.f * S, 60);
	for (int32 i = 0; i < 3; ++i)
	{
		const bool bSel = i == PauseIndex;
		const FVector2f BP(X, Y + (1.f - A) * 12.f * S * (i + 1));
		const FVector2f BS(520.f * S, 58.f * S);
		PauseButtons[i] = { BP, BS };
		Box(C, BP, BS, bSel ? FLinearColor(1, 1, 1, 0.96f * A) : FLinearColor(1, 1, 1, 0.07f * A), RoundedBrush());
		const FVector2f TS = Measure(PauseLabels[i], BF);
		Text(C, PauseLabels[i], BF, FVector2f(BP.X + 26.f * S, BP.Y + (BS.Y - TS.Y) * 0.5f), bSel ? FLinearColor(0.03f, 0.03f, 0.05f, A) : FLinearColor(1, 1, 1, 0.9f * A));
		Y += 70.f * S;
	}
	Y += 20.f * S;
	float HX = X;
	const FSlateFontInfo HF = Font("Regular", 14.f * S);
	HX += PaintKeyChip(C, TEXT("ENTER"), FVector2f(HX, Y), S, A).X + 8.f * S;
	Text(C, TEXT("Select"), HF, FVector2f(HX, Y + 3.f * S), FLinearColor(1, 1, 1, 0.8f * A));
	HX += 110.f * S;
	HX += PaintKeyChip(C, TEXT("ESC"), FVector2f(HX, Y), S, A).X + 8.f * S;
	Text(C, TEXT("Resume"), HF, FVector2f(HX, Y + 3.f * S), FLinearColor(1, 1, 1, 0.8f * A));
}

int32 SBlyskuchIslandHUD::OnPaint(const FPaintArgs& Args, const FGeometry& Geo, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& Out, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FCtx C{ Geo, Out, LayerId };
	const FVector2f Size = FVector2f(Geo.GetLocalSize());
	const float S = Size.Y / 1080.f;

	// Teleport: quick fade from black.
	const float TF = Time - TeleportFlash;
	if (Overlay == EOverlay::None)
	{
		PaintBanner(C, Size, S);
		PaintRadar(C, Size, S);
		PaintReadout(C, Size, S);
		PaintNavigator(C, Size, S);
		PaintClock(C, Size, S);
		PaintWeatherPanel(C, Size, S);
		PaintSpeedo(C, Size, S);
		PaintPrompt(C, Size, S);
	}
	else if (Overlay == EOverlay::Weather)
	{
		PaintWeather(C, Size, S);
	}
	else if (Overlay == EOverlay::Map)
	{
		PaintMap(C, Size, S);
	}
	else
	{
		PaintPause(C, Size, S);
	}
	if (TF >= 0.f && TF < 0.6f)
	{
		Box(C, FVector2f::ZeroVector, Size, FLinearColor(0, 0, 0, 1.f - Smooth(0.f, 0.6f, TF)));
	}
	// the loading screen stays up until the island has streamed in around the player
	if (LoadingArt.IsValid() && Owner.IsValid())
	{
		const float LA = Owner->GetLoadingAlpha();
		if (LA > 0.f)
		{
			SBlyskuchLoading::Paint(C, Size, *LoadingArt, 6.f + Time, LA);
		}
	}
	return C.Layer;
}

// ------------------------------------------------------------------------------------------ weather
void SBlyskuchIslandHUD::PaintWeatherPanel(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	const ABlyskuchWeather* W = PC ? PC->GetWeather() : nullptr;
	if (!PC || !PC->GetPawn() || !W)
	{
		return;
	}
	const FBlyskuchConditions Cn = W->GetConditions(PC->GetPlayerLocation());
	const float PW = 300.f * S;
	const FVector2f Pos(Size.X - PW - 43.f * S, 48.f * S + 96.f * S);
	FString Syn1, Syn2;
	if (!Cn.Synopsis.Split(TEXT(" · "), &Syn1, &Syn2))
	{
		Syn1 = Cn.Synopsis;
	}
	const float H = (Syn2.IsEmpty() ? 118.f : 138.f) * S;
	Box(C, Pos, FVector2f(PW, H), Panel, RoundedBrush());
	const float X = Pos.X + 14.f * S;
	float Y = Pos.Y + 10.f * S;
	const FLinearColor SkyCol = Cn.bThunder || Cn.Hail > 0.5f ? Volt : FLinearColor::White;
	Text(C, Cn.Sky.ToUpper(), Font("Black", 19.f * S), FVector2f(X, Y), SkyCol, true);
	Y += 28.f * S;
	const float WS = float(Cn.Wind.Size());
	Text(C, FString::Printf(TEXT("%.0f°C · dew %.0f° · %.0f hPa"), Cn.T, Cn.Td, Cn.Pressure), Font("Bold", 14.f * S), FVector2f(X, Y), FLinearColor(1, 1, 1, 0.92f));
	Y += 22.f * S;
	Text(C, WS < 0.5f ? FString(TEXT("Calm")) : FString::Printf(TEXT("Wind %s %.0f m/s"), Compass(BearingOf(Cn.Wind) + 180.f), WS),
		Font("Bold", 14.f * S), FVector2f(X, Y), FLinearColor(1, 1, 1, 0.92f));
	Y += 24.f * S;
	const FSlateFontInfo SF = Font("Regular", 12.f * S);
	Text(C, Syn1, SF, FVector2f(X, Y), Cyan);
	if (!Syn2.IsEmpty())
	{
		Text(C, Syn2, SF, FVector2f(X, Y + 18.f * S), Cyan);
	}
}

void SBlyskuchIslandHUD::PaintFronts(FCtx& C, const ABlyskuchWeather* W, FVector2f Pos, float MS, float WindowKm, float S, float A) const
{
	const FBlyskuchSynoptic& Syn = W->GetSynoptic();
	auto ToScreen = [&](const FVector2D& Km) { return Pos + FVector2f(float(Km.X / WindowKm + 0.5), float(Km.Y / WindowKm + 0.5)) * MS; };
	auto Inside = [&](FVector2f P) { return P.X >= Pos.X && P.Y >= Pos.Y && P.X <= Pos.X + MS && P.Y <= Pos.Y + MS; };
	const FLinearColor Blue(0.15f, 0.45f, 1.f, A), Red(1.f, 0.2f, 0.15f, A), Purple(0.75f, 0.3f, 0.95f, A);
	TArray<FVector2D> Line;
	for (const FBlyskuchCyclone& Cy : Syn.GetCyclones())
	{
		if (Cy.Maturity() < 0.15f)
		{
			continue;
		}
		for (int32 Type = 0; Type < 3; ++Type)
		{
			Cy.FrontLine(Type, Line);
			if (Line.Num() < 2) continue;
			const FLinearColor Col = Type == 0 ? Blue : Type == 1 ? Red : Purple;
			// screen points, split where the line leaves the map
			TArray<FVector2f> Run;
			float Along = 0.f;
			float NextSym = 18.f * S;
			int32 SymIdx = 0;
			auto Flush = [&]()
			{
				if (Run.Num() >= 2) Polyline(C, Run, Col, 3.f * S);
				Run.Reset();
			};
			for (int32 k = 0; k < Line.Num(); ++k)
			{
				const FVector2f P = ToScreen(Line[k]);
				if (!Inside(P))
				{
					Flush();
					continue;
				}
				if (Run.Num() > 0)
				{
					const FVector2f Q = Run.Last();
					const FVector2f D = P - Q;
					const float L = D.Size();
					// symbols on the side the front moves into: triangles (cold), half discs (warm), both (occluded)
					while (L > 0.f && Along + L >= NextSym)
					{
						const float T = (NextSym - Along) / L;
						const FVector2f M = Q + D * T;
						const FVector2f Dir = D / L;
						const FVector2f Nrm(Dir.Y, -Dir.X);
						const float Sz = 7.f * S;
						const bool bTri = Type == 0 || (Type == 2 && SymIdx % 2 == 0);
						if (bTri)
						{
							for (float f = 1.f; f > 0.15f; f -= 0.28f)
							{
								const FVector2f A0 = M - Dir * Sz * f, A1 = M + Dir * Sz * f, Tip = M + Nrm * Sz * 1.5f * f;
								Polyline(C, { A0, Tip, A1, A0 }, Col, 2.f * S);
							}
						}
						else
						{
							for (float f = 1.f; f > 0.15f; f -= 0.28f)
							{
								TArray<FVector2f> Arc;
								for (int32 a = 0; a <= 8; ++a)
								{
									const float Ang = PI * a / 8.f;
									Arc.Add(M + Dir * (FMath::Cos(Ang) * Sz * f) + Nrm * (FMath::Sin(Ang) * Sz * f));
								}
								Polyline(C, Arc, Col, 2.f * S);
							}
						}
						++SymIdx;
						NextSym += 34.f * S;
					}
					Along += L;
				}
				Run.Add(P);
			}
			Flush();
		}
	}
	// pressure centres: Н (low), В (high), Т for tropical lows
	const FSlateFontInfo BF = Font("Black", 22.f * S);
	const FSlateFontInfo PF = Font("Bold", 11.f * S);
	for (const FBlyskuchCyclone& Cy : Syn.GetCyclones())
	{
		const FVector2f P = ToScreen(Cy.Pos);
		if (!Inside(P) || Cy.Depth < 1.5f) continue;
		const bool bTrop = Cy.Kind == EBlyskuchSystem::Tropical;
		TextCentered(C, bTrop ? TEXT("T") : TEXT("L"), BF, P.X, P.Y - 14.f * S, (bTrop ? FLinearColor(1.f, 0.6f, 0.1f) : Red).CopyWithNewOpacity(A), true);
		TextCentered(C, FString::Printf(TEXT("%.0f"), Syn.Pressure(Cy.Pos)), PF, P.X, P.Y + 10.f * S, FLinearColor(1, 1, 1, 0.85f * A), true);
		// motion arrow
		const FVector2f Dir(float(Cy.Dir.X), float(Cy.Dir.Y));
		const FVector2f Nr(Dir.Y, -Dir.X);
		const FVector2f Tip = P + Dir * 52.f * S;
		Polyline(C, { P + Dir * 22.f * S, Tip }, FLinearColor(1, 1, 1, 0.6f * A), 2.f * S);
		Polyline(C, { Tip - Dir * 8.f * S + Nr * 5.f * S, Tip, Tip - Dir * 8.f * S - Nr * 5.f * S }, FLinearColor(1, 1, 1, 0.6f * A), 2.f * S);
	}
	for (const FBlyskuchHigh& Hi : Syn.GetHighs())
	{
		const FVector2f P = ToScreen(Hi.Pos);
		if (!Inside(P)) continue;
		TextCentered(C, TEXT("H"), BF, P.X, P.Y - 14.f * S, Blue, true);
		TextCentered(C, FString::Printf(TEXT("%.0f"), Syn.Pressure(Hi.Pos)), PF, P.X, P.Y + 10.f * S, FLinearColor(1, 1, 1, 0.85f * A), true);
	}
}

void SBlyskuchIslandHUD::PaintWeather(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	const ABlyskuchWeather* W = PC ? PC->GetWeather() : nullptr;
	if (!W)
	{
		return;
	}
	const float A = EaseOutCubic(OverlayTime / 0.3f);
	Box(C, FVector2f::ZeroVector, Size, FLinearColor(0.01f, 0.015f, 0.025f, 0.92f * A));
	const float MS = FMath::Min(Size.Y * 0.86f, Size.X * 0.56f);
	const FVector2f Pos(Size.X * 0.05f, (Size.Y - MS) * 0.5f);
	const float Win = ABlyskuchWeather::ProductWindowKm(WScale);
	auto ToScreen = [&](const FVector2D& Km) { return Pos + FVector2f(float(Km.X / Win + 0.5), float(Km.Y / Win + 0.5)) * MS; };
	auto DrawTex = [&](FSlateBrush& B, UTexture2D* T, FVector2f P, float Sz, const FLinearColor& Tint)
	{
		if (!T) return;
		B.DrawAs = ESlateBrushDrawType::Image;
		B.SetResourceObject(T);
		B.ImageSize = FVector2f(float(T->GetSizeX()), float(T->GetSizeY()));
		FSlateDrawElement::MakeBox(C.Out, C.Next(), C.Geo.ToPaintGeometry(FVector2D(Sz, Sz), FSlateLayoutTransform(FVector2D(P))), &B, ESlateDrawEffect::None, Tint);
	};

	// base map: sea and coasts, the island itself from the world map
	Box(C, Pos - FVector2f(5.f * S), FVector2f(MS + 10.f * S), FLinearColor(1, 1, 1, 0.12f * A), RoundedBrush());
	DrawTex(GeoBrush, W->GetGeoTexture(WScale), Pos, MS, FLinearColor(1, 1, 1, A));
	if (bHasMap && WScale <= 1)
	{
		const float Isl = MS * 64.f / Win;
		FSlateBrush B = MapBrush;
		FSlateDrawElement::MakeBox(C.Out, C.Next(), C.Geo.ToPaintGeometry(FVector2D(Isl, Isl), FSlateLayoutTransform(FVector2D(Pos + FVector2f((MS - Isl) * 0.5f)))),
			&B, ESlateDrawEffect::None, FLinearColor(0.75f, 0.75f, 0.75f, A));
	}
	if (WProduct == int32(EBlyskuchProduct::Radar))
	{
		Box(C, Pos, FVector2f(MS), FLinearColor(0, 0, 0, 0.35f * A));
	}
	const bool bReady = W->IsProductReady();
	if (bReady)
	{
		DrawTex(ProductBrush, W->GetProductTexture(), Pos, MS, FLinearColor(1, 1, 1, A));
	}
	else
	{
		TextCentered(C, TEXT("Loading data…"), Font("Bold", 18.f * S), Pos.X + MS * 0.5f, Pos.Y + MS * 0.5f - 10.f * S, FLinearColor(1, 1, 1, 0.7f * A), true);
	}
	// overlays: fronts on the analysis (and faintly on the big satellite view), the island outline, range rings, the player
	if (WProduct == int32(EBlyskuchProduct::Synoptic) || (WScale == 2 && WProduct != int32(EBlyskuchProduct::Radar)))
	{
		PaintFronts(C, W, Pos, MS, Win, S, (WProduct == int32(EBlyskuchProduct::Synoptic) ? 1.f : 0.55f) * A);
	}
	if (WScale >= 1)
	{
		const FVector2f I0 = ToScreen(FVector2D(-32, -32)), I1 = ToScreen(FVector2D(32, 32));
		Polyline(C, { I0, FVector2f(I1.X, I0.Y), I1, FVector2f(I0.X, I1.Y), I0 }, Volt.CopyWithNewOpacity(0.8f * A), 1.5f * S);
	}
	if (WProduct == int32(EBlyskuchProduct::Radar) && WScale <= 1)
	{
		const FVector2f Ctr = ToScreen(WScale == 0 ? W->GetRadarSite() : FVector2D::ZeroVector);
		const float Step = WScale == 0 ? 10.f : 100.f;
		if (WScale == 0)
		{
			// the radar tower
			Box(C, Ctr - FVector2f(3.f * S, 3.f * S), FVector2f(6.f * S, 6.f * S), FLinearColor(1, 1, 1, 0.9f * A));
		}
		for (int32 r = 1; r <= 3; ++r)
		{
			TArray<FVector2f> Ring;
			for (int32 a = 0; a <= 64; ++a)
			{
				const float Ang = 2.f * PI * a / 64.f;
				Ring.Add(Ctr + FVector2f(FMath::Cos(Ang), FMath::Sin(Ang)) * (r * Step / Win * MS));
			}
			Polyline(C, Ring, FLinearColor(1, 1, 1, 0.16f * A), 1.f * S);
			Text(C, FString::Printf(TEXT("%.0f km"), r * Step), Font("Regular", 10.f * S), Ctr + FVector2f(4.f * S, -r * Step / Win * MS - 14.f * S), FLinearColor(1, 1, 1, 0.45f * A));
		}
	}
	if (APawn* Pawn = PC->GetPawn())
	{
		if (WScale <= 1)
		{
			const FVector2f P = ToScreen(ABlyskuchWeather::ToKm(Pawn->GetActorLocation()));
			PaintArrow(C, P, PC->GetPlayerYaw(), (WScale == 0 ? 12.f : 9.f) * S, Cyan.CopyWithNewOpacity(A));
		}
	}
	// north marker and scale bar
	TextCentered(C, TEXT("N"), Font("Black", 14.f * S), Pos.X + MS * 0.5f, Pos.Y + 6.f * S, FLinearColor(1, 1, 1, 0.9f * A), true);
	{
		const float BarKm = WScale == 0 ? 10.f : WScale == 1 ? 100.f : 500.f;
		const float BL = BarKm / Win * MS;
		const FVector2f B0(Pos.X + 16.f * S, Pos.Y + MS - 20.f * S);
		Polyline(C, { B0, B0 + FVector2f(BL, 0.f) }, FLinearColor(1, 1, 1, 0.9f * A), 3.f * S);
		Text(C, FString::Printf(TEXT("%.0f km"), BarKm), Font("Bold", 11.f * S), B0 + FVector2f(0.f, -20.f * S), FLinearColor(1, 1, 1, 0.9f * A), true);
	}

	// right column
	const float LX = Pos.X + MS + 56.f * S;
	const float RW = Size.X - LX - 50.f * S;
	float Y = Pos.Y;
	Text(C, ProductNames[WProduct], Font("Black", 34.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, A));
	Y += 50.f * S;
	if (bReady)
	{
		const double Fh = W->GetProductFrameHours();
		const int32 Day = FMath::FloorToInt(Fh / 24.0) + 1;
		const double Hd = FMath::Fmod(Fh, 24.0);
		const int32 HH = FMath::FloorToInt(Hd), MM = FMath::Clamp(FMath::FloorToInt((Hd - HH) * 60.0), 0, 59);
		const int32 Ago = FMath::RoundToInt((W->GetGameHours() - Fh) * 60.0);
		FString Label = FString::Printf(TEXT("Frame: day %d, %02d:%02d"), Day, HH, MM);
		if (Ago > 2)
		{
			Label += Ago >= 120 ? FString::Printf(TEXT("  (%d h %02d min ago)"), Ago / 60, Ago % 60) : FString::Printf(TEXT("  (%d min ago)"), Ago);
		}
		Text(C, Label, Font("Bold", 15.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.85f * A));
	}
	Y += 24.f * S;
	Text(C, W->IsProductLoop() ? TEXT("▶ Loop (SPACE · live frame)") : W->ProductHasLoop() ? TEXT("● Live frame (SPACE · loop)") : TEXT("● Live frame"),
		Font("Regular", 13.f * S), FVector2f(LX, Y), (W->IsProductLoop() ? Volt : Cyan).CopyWithNewOpacity(A));
	Y += 36.f * S;

	// product and scale tabs
	const FSlateFontInfo TF = Font("Bold", 13.f * S);
	float TX = LX;
	for (int32 i = 0; i < 4; ++i)
	{
		const FString L = FString::Printf(TEXT("%d  %s"), i + 1, ProductShort[i]);
		const FVector2f TS = Measure(L, TF);
		const bool bSel = i == WProduct;
		Box(C, FVector2f(TX, Y), FVector2f(TS.X + 20.f * S, 30.f * S), bSel ? FLinearColor(1, 1, 1, 0.95f * A) : FLinearColor(1, 1, 1, 0.07f * A), RoundedBrush());
		Text(C, L, TF, FVector2f(TX + 10.f * S, Y + (30.f * S - TS.Y) * 0.5f), bSel ? FLinearColor(0.03f, 0.03f, 0.05f, A) : FLinearColor(1, 1, 1, 0.85f * A));
		TX += TS.X + 28.f * S;
	}
	Y += 40.f * S;
	TX = LX;
	for (int32 i = 0; i < 3; ++i)
	{
		const FVector2f TS = Measure(ScaleNames[i], TF);
		const bool bSel = i == WScale;
		Box(C, FVector2f(TX, Y), FVector2f(TS.X + 20.f * S, 30.f * S), bSel ? Volt.CopyWithNewOpacity(0.95f * A) : FLinearColor(1, 1, 1, 0.07f * A), RoundedBrush());
		Text(C, ScaleNames[i], TF, FVector2f(TX + 10.f * S, Y + (30.f * S - TS.Y) * 0.5f), bSel ? FLinearColor(0.03f, 0.03f, 0.05f, A) : FLinearColor(1, 1, 1, 0.85f * A));
		TX += TS.X + 28.f * S;
	}
	Y += 50.f * S;

	// legend
	const FSlateFontInfo LF = Font("Regular", 11.f * S);
	if (WProduct == int32(EBlyskuchProduct::Radar) || WProduct == int32(EBlyskuchProduct::SatIR))
	{
		const bool bRadar = WProduct == int32(EBlyskuchProduct::Radar);
		const int32 Steps = 60;
		const float BW = FMath::Min(RW, 520.f * S);
		static const FLinearColor RadarT[] = { FLinearColor(0.02f, 0.55f, 0.6f), FLinearColor(0.0f, 0.45f, 0.9f), FLinearColor(0.02f, 0.1f, 0.85f),
			FLinearColor(0.02f, 0.9f, 0.05f), FLinearColor(0.0f, 0.72f, 0.0f), FLinearColor(0.0f, 0.5f, 0.0f), FLinearColor(1.0f, 0.95f, 0.0f),
			FLinearColor(0.9f, 0.72f, 0.0f), FLinearColor(1.0f, 0.55f, 0.0f), FLinearColor(1.0f, 0.0f, 0.0f), FLinearColor(0.8f, 0.0f, 0.0f),
			FLinearColor(0.6f, 0.0f, 0.05f), FLinearColor(1.0f, 0.0f, 1.0f), FLinearColor(0.6f, 0.35f, 0.8f), FLinearColor(1.f, 1.f, 1.f) };
		for (int32 k = 0; k < Steps; ++k)
		{
			const float U = (k + 0.5f) / Steps;
			FLinearColor Col;
			if (bRadar)
			{
				Col = RadarT[FMath::Clamp(int32(U * 70.f / 5.f), 0, 14)];
			}
			else
			{
				const float Tc = 30.f - U * 115.f;
				const float G = FMath::Clamp((32.f - Tc) / 75.f, 0.f, 1.f);
				Col = Tc > -40.f ? FLinearColor(G, G, G) : Tc > -50.f ? FLinearColor(0.3f, 0.5f, 0.95f) : Tc > -56.f ? FLinearColor(0.1f, 0.8f, 0.2f)
					: Tc > -62.f ? FLinearColor(1.f, 0.9f, 0.1f) : Tc > -68.f ? FLinearColor(1.f, 0.35f, 0.05f) : Tc > -74.f ? FLinearColor(0.55f, 0.f, 0.f)
					: Tc > -80.f ? FLinearColor(0.08f, 0.08f, 0.08f) : FLinearColor::White;
			}
			Box(C, FVector2f(LX + BW * k / Steps, Y), FVector2f(BW / Steps + 1.f, 14.f * S), Col.CopyWithNewOpacity(A));
		}
		for (int32 k = 0; k <= 7; ++k)
		{
			const float U = k / 7.f;
			const FString L = bRadar ? FString::Printf(TEXT("%.0f"), 5.f + U * 70.f) : FString::Printf(TEXT("%.0f°"), 30.f - U * 115.f);
			Text(C, L, LF, FVector2f(LX + BW * U - 6.f * S, Y + 18.f * S), FLinearColor(1, 1, 1, 0.7f * A));
		}
		Text(C, bRadar ? TEXT("Reflectivity, dBZ: green rain, yellow and red downpour, magenta hail")
			: TEXT("Cloud top temperature: coloured blobs are thunderstorm tops"), LF, FVector2f(LX, Y + 36.f * S), FLinearColor(1, 1, 1, 0.6f * A));
		Y += 64.f * S;
	}
	else if (WProduct == int32(EBlyskuchProduct::Synoptic))
	{
		Text(C, TEXT("Isobars every 4 hPa · L low, H high, T tropical depression"), LF, FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.7f * A));
		Y += 18.f * S;
		Text(C, TEXT("blue with triangles: cold front · red with half discs: warm front · purple: occlusion"), LF, FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.7f * A));
		Y += 18.f * S;
		Text(C, TEXT("shading: red warm sector, blue cold air, green precipitation"), LF, FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.7f * A));
		Y += 30.f * S;
	}
	else
	{
		Text(C, TEXT("White: clouds in reflected sunlight; dark at night (use infrared)"), LF, FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.7f * A));
		Y += 30.f * S;
	}

	// now, here
	if (APawn* Pawn = PC->GetPawn())
	{
		const FBlyskuchConditions Cn = W->GetConditions(Pawn->GetActorLocation());
		FString Head = FString::Printf(TEXT("%s · %s"), *W->GetDateText(), *W->GetClockText());
		if (W->GetTimeScale() > 1.01f) Head += FString::Printf(TEXT(" · time ×%.0f"), W->GetTimeScale());
		Text(C, Head, Font("Bold", 15.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, A));
		Y += 24.f * S;
		Text(C, FString::Printf(TEXT("%s · %.0f°C, dew %.0f° · %.0f hPa · wind %s %.0f m/s"), *Cn.Sky, Cn.T, Cn.Td, Cn.Pressure,
			Compass(BearingOf(Cn.Wind) + 180.f), Cn.Wind.Size()), Font("Regular", 14.f * S), FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.85f * A));
		Y += 22.f * S;
		Text(C, Cn.Synopsis, Font("Regular", 14.f * S), FVector2f(LX, Y), Cyan.CopyWithNewOpacity(A));
		Y += 36.f * S;
	}
	// weather systems, nearest first
	{
		const FBlyskuchSynoptic& Syn = W->GetSynoptic();
		struct FRow { float D; FString T; };
		TArray<FRow> Rows;
		for (const FBlyskuchCyclone& Cy : Syn.GetCyclones())
		{
			const float D = float(Cy.Pos.Size());
			if (D > 2600.f || Cy.Depth < 1.5f) continue;
			const TCHAR* Name = Cy.Kind == EBlyskuchSystem::Tropical ? TEXT("Tropical depression") : Cy.Occlusion > 0.6f ? TEXT("Occluded low") : TEXT("Low");
			Rows.Add({ D, FString::Printf(TEXT("%s %.0f hPa · %.0f km %s · moving %s, %.0f km/h"), Name, Syn.Pressure(Cy.Pos), D,
				Compass(BearingOf(Cy.Pos)), Compass(BearingOf(Cy.Dir)), Cy.Speed * 3.6f) });
		}
		for (const FBlyskuchHigh& Hi : Syn.GetHighs())
		{
			const float D = float(Hi.Pos.Size());
			if (D > 2600.f) continue;
			Rows.Add({ D + 1.f, FString::Printf(TEXT("%s %.0f hPa · %.0f km %s"), Hi.bFixed ? TEXT("Subtropical high") : TEXT("High"),
				Syn.Pressure(Hi.Pos), D, Compass(BearingOf(Hi.Pos))) });
		}
		Rows.Sort([](const FRow& L, const FRow& R) { return L.D < R.D; });
		Text(C, TEXT("SYSTEMS"), Font("Bold", 12.f * S, 200), FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.55f * A));
		Y += 22.f * S;
		const FSlateFontInfo RF = Font("Regular", 13.f * S);
		for (int32 k = 0; k < FMath::Min(Rows.Num(), 6); ++k)
		{
			Text(C, Rows[k].T, RF, FVector2f(LX, Y), FLinearColor(1, 1, 1, 0.82f * A));
			Y += 20.f * S;
		}
	}
	Text(C, TEXT("1–4 / TAB product · Q/E, wheel zoom · SPACE loop · [ ] time speed · R / G / Esc close"),
		Font("Bold", 11.f * S, 100), FVector2f(LX, Pos.Y + MS - 16.f * S), FLinearColor(1, 1, 1, 0.55f * A));
}
