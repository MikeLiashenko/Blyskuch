// In-game HUD pieces for story mode: radar (minimap) with roads and the route, navigator, speedometer, clock and the
// "get in" prompt. Included from SBlyskuchIslandHUD.cpp.

void SBlyskuchIslandHUD::PaintRadar(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC || !PC->GetPawn())
	{
		return;
	}
	const bool bDrive = PC->GetPlayMode() == EBlyskuchPlayMode::Driving;
	const bool bFly = PC->GetPlayMode() == EBlyskuchPlayMode::Fly;
	const FVector2f RS(340.f * S, 220.f * S);
	const FVector2f Pos(44.f * S, Size.Y - RS.Y - 44.f * S);
	const FVector Me = PC->GetPlayerLocation();
	const float ViewYaw = PC->GetViewYaw();
	// metres per pixel: zoom out with speed (and altitude in the free camera)
	static float Zoom = 1.3f;
	const float Speed = PC->GetPlayerSpeed();
	const float WantZoom = bFly ? FMath::Clamp(2.f + float(Me.Z) / 2000.f, 2.f, 30.f) : bDrive ? FMath::Lerp(2.0f, 4.6f, FMath::Clamp(Speed / 3500.f, 0.f, 1.f)) : 1.3f;
	Zoom = FMath::FInterpTo(Zoom, WantZoom, 1.f / 60.f, 1.5f);
	const float Px = 1.f / (Zoom * 100.f) * S;    // screen px per cm
	const FVector2f Anchor = Pos + FVector2f(RS.X * 0.5f, RS.Y * 0.64f);
	const float Yr = FMath::DegreesToRadians(ViewYaw);
	const FVector2f F(FMath::Cos(Yr), FMath::Sin(Yr));
	const FVector2f Rt(-F.Y, F.X);
	auto ToScreen = [&](const FVector& W)
	{
		const FVector2f D(float(W.X - Me.X), float(W.Y - Me.Y));
		return Anchor + FVector2f(FVector2f::DotProduct(D, Rt), -FVector2f::DotProduct(D, F)) * Px;
	};
	auto Clamp = [&](FVector2f P, float M)
	{
		return FVector2f(FMath::Clamp(P.X, Pos.X + M, Pos.X + RS.X - M), FMath::Clamp(P.Y, Pos.Y + M, Pos.Y + RS.Y - M));
	};

	// frame
	Box(C, Pos - FVector2f(4.f * S), RS + FVector2f(8.f * S), FLinearColor(0.f, 0.f, 0.f, 0.55f), RoundedBrush());
	const FGeometry Clip = C.Geo.MakeChild(RS, FSlateLayoutTransform(Pos));
	C.Out.PushClip(FSlateClippingZone(Clip));
	Box(C, Pos, RS, FLinearColor(0.045f, 0.06f, 0.055f, 0.86f));
	// terrain / sea from the island map, rotated with the camera
	if (bHasMap)
	{
		const float ExtCm = (RS.X + RS.Y) * 1.1f / Px;    // covers the rotated frame
		const float Win = ExtCm / float(2.0 * WorldHalf);
		const FVector2f UV = WorldToUV(Me);
		FSlateBrush B = MapBrush;
		B.SetUVRegion(FBox2f(UV - FVector2f(Win * 0.5f), UV + FVector2f(Win * 0.5f)));
		const float D = ExtCm * Px;
		const float Phi = FMath::DegreesToRadians(-90.f - ViewYaw);
		FSlateDrawElement::MakeBox(C.Out, C.Next(), C.Geo.ToPaintGeometry(FVector2f(D, D), FSlateLayoutTransform(Anchor - FVector2f(D * 0.5f)),
			FSlateRenderTransform(FQuat2D(Phi)), FVector2f(0.5f, 0.5f)), &B, ESlateDrawEffect::None, FLinearColor(0.42f, 0.46f, 0.44f, 0.75f));
	}
	// roads
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	if (G.IsLoaded())
	{
		const float R = (RS.Size() * 0.7f) / Px;
		TArray<int32> Ch;
		G.QueryChains(FBox2D(FVector2D(Me.X - R, Me.Y - R), FVector2D(Me.X + R, Me.Y + R)), Ch);
		const int32 Layer = C.Next();
		C.Next();
		TArray<FVector2f> Line;
		for (int32 c : Ch)
		{
			const FBlyskuchRoadGraph::FChain& K = G.GetChains()[c];
			Line.Reset();
			for (int32 n : K.Nodes) Line.Add(ToScreen(G.Pos(n)));
			const float Wd = (K.Type == 3 ? 4.6f : K.Type == 1 ? 3.6f : K.Type == 2 ? 2.4f : 2.8f) * S * FMath::Clamp(1.6f / Zoom, 0.55f, 1.25f);
			const FLinearColor Col = K.Type == 3 ? FLinearColor(0.86f, 0.76f, 0.46f, 0.95f) : K.Type == 2 ? FLinearColor(0.52f, 0.52f, 0.5f, 0.9f)
				: FLinearColor(0.74f, 0.75f, 0.76f, 0.95f);
			FSlateDrawElement::MakeLines(C.Out, Layer, C.Geo.ToPaintGeometry(), Line, ESlateDrawEffect::None, Col, true, Wd);
		}
	}
	// route
	const FBlyskuchRoute& Ro = PC->GetRoute();
	if (Ro.bActive && Ro.Points.Num() > 0)
	{
		TArray<FVector2f> Line;
		Line.Add(Anchor);
		const float Far = (RS.Size() * 0.8f) / Px;
		for (int32 i = Ro.Progress; i < Ro.Points.Num(); ++i)
		{
			Line.Add(ToScreen(Ro.Points[i]));
			if (FVector::Dist2D(Ro.Points[i], Me) > Far) break;
		}
		Polyline(C, Line, FLinearColor(0.f, 0.f, 0.f, 0.55f), 8.f * S);
		Polyline(C, Line, RouteCol, 5.f * S);
	}
	// north
	{
		const FVector2f N = Clamp(ToScreen(Me + FVector(0, -1e7, 0)), 12.f * S);
		Box(C, N - FVector2f(10.f * S), FVector2f(20.f * S), FLinearColor(0.f, 0.f, 0.f, 0.7f), RoundedBrush());
		TextCentered(C, TEXT("N"), Font("Black", 11.f * S), N.X, N.Y - 8.f * S, FLinearColor::White);
	}
	// destination and car
	if (Ro.bActive)
	{
		const FVector2f D = Clamp(ToScreen(Ro.Dest), 9.f * S);
		Box(C, D - FVector2f(8.f * S), FVector2f(16.f * S), FLinearColor(0, 0, 0, 0.8f), RoundedBrush());
		Box(C, D - FVector2f(5.5f * S), FVector2f(11.f * S), RouteCol, RoundedBrush());
	}
	if (const ABlyskuchCar* Car = PC->GetCar())
	{
		if (!bDrive)
		{
			const FVector2f CP = Clamp(ToScreen(Car->GetActorLocation()), 10.f * S);
			Box(C, CP - FVector2f(9.f * S, 6.f * S), FVector2f(18.f * S, 12.f * S), FLinearColor(0, 0, 0, 0.8f), RoundedBrush());
			Box(C, CP - FVector2f(7.f * S, 4.f * S), FVector2f(14.f * S, 8.f * S), FLinearColor(0.3f, 0.7f, 1.f), RoundedBrush());
		}
	}
	// the player: heading relative to the camera (up = where the camera looks)
	PaintArrow(C, Anchor, PC->GetPlayerYaw() - ViewYaw - 90.f, 10.f * S, FLinearColor::White);
	C.Out.PopClip();
	// thin bar under the radar: GTA style health-ish strip shows the time speed / storm warning colour
	const ABlyskuchWeather* W = PC->GetWeather();
	const bool bStorm = W && W->GetConditions(Me).bThunder;
	Box(C, FVector2f(Pos.X, Pos.Y + RS.Y + 6.f * S), FVector2f(RS.X, 5.f * S), bStorm ? Volt.CopyWithNewOpacity(0.9f) : FLinearColor(0.3f, 0.75f, 0.45f, 0.85f));
}

void SBlyskuchIslandHUD::PaintTurnIcon(FCtx& C, FVector2f Ct, float Sz, int32 Dir, float Angle, const FLinearColor& Col) const
{
	const float W = Sz * 0.16f;
	if (Dir == 2)
	{
		// destination flag
		Polyline(C, { Ct + FVector2f(-Sz * 0.3f, Sz * 0.55f), Ct + FVector2f(-Sz * 0.3f, -Sz * 0.55f) }, Col, W);
		for (int32 r = 0; r < 3; ++r)
			for (int32 q = 0; q < 4; ++q)
				if ((r + q) % 2 == 0)
					Box(C, Ct + FVector2f(-Sz * 0.3f + q * Sz * 0.17f, -Sz * 0.55f + r * Sz * 0.15f), FVector2f(Sz * 0.17f, Sz * 0.15f), Col);
		return;
	}
	const FVector2f Base = Ct + FVector2f(0.f, Sz * 0.6f);
	const FVector2f Mid = Ct + FVector2f(0.f, Dir == 0 ? -Sz * 0.1f : 0.f);
	// exit direction: straight up, or bent by the turn angle (sharper turns point further back)
	const float A = Dir == 0 ? 0.f : FMath::DegreesToRadians(FMath::Clamp(FMath::Abs(Angle), 45.f, 150.f)) * float(Dir);
	const FVector2f Out(FMath::Sin(A), -FMath::Cos(A));
	const FVector2f Tip = Mid + Out * (Dir == 0 ? Sz * 0.5f : Sz * 0.55f);
	Polyline(C, { Base, Mid, Tip }, Col, W);
	const FVector2f Side(-Out.Y, Out.X);
	const FVector2f H = Tip + Out * Sz * 0.12f;
	for (float k = 0.f; k <= 1.f; k += 0.25f)
	{
		Polyline(C, { H, Tip - Out * Sz * 0.28f * (1.f - k * 0.3f) + Side * Sz * 0.26f * (1.f - k), H, Tip - Out * Sz * 0.28f * (1.f - k * 0.3f) - Side * Sz * 0.26f * (1.f - k) }, Col, W * 0.9f);
	}
}

void SBlyskuchIslandHUD::PaintNavigator(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC)
	{
		return;
	}
	const FBlyskuchRoute& R = PC->GetRoute();
	const float SinceArrive = PC->GetGameTime() - R.Arrived;
	if (!R.bActive && !(SinceArrive >= 0.f && SinceArrive < 5.f))
	{
		return;
	}
	auto Dist = [](float Cm)
	{
		const float M = Cm / 100.f;
		if (M >= 1000.f) return FString::Printf(TEXT("%.1f km"), M / 1000.f);
		if (M >= 100.f) return FString::Printf(TEXT("%d m"), FMath::RoundToInt(M / 50.f) * 50);
		return FString::Printf(TEXT("%d m"), FMath::Max(10, FMath::RoundToInt(M / 10.f) * 10));
	};
	const FVector2f PS(470.f * S, 92.f * S);
	const FVector2f Pos((Size.X - PS.X) * 0.5f, 34.f * S);
	Box(C, Pos, PS, FLinearColor(0.02f, 0.02f, 0.03f, 0.78f), RoundedBrush());
	// icon tile
	const FVector2f Tile(PS.Y, PS.Y);
	Box(C, Pos, Tile, R.bActive ? RouteCol : FLinearColor(0.3f, 0.8f, 0.45f), RoundedBrush());
	if (!R.bActive)
	{
		PaintTurnIcon(C, Pos + Tile * 0.5f, 34.f * S, 2, 0.f, FLinearColor::White);
		Text(C, TEXT("You have arrived"), Font("Black", 24.f * S), FVector2f(Pos.X + Tile.X + 20.f * S, Pos.Y + 16.f * S), FLinearColor::White);
		Text(C, TEXT("Route finished"), Font("Regular", 14.f * S), FVector2f(Pos.X + Tile.X + 20.f * S, Pos.Y + 52.f * S), FLinearColor(1, 1, 1, 0.7f));
		return;
	}
	PaintTurnIcon(C, Pos + Tile * 0.5f, 34.f * S, R.TurnDir, R.TurnAngle, FLinearColor::White);
	const float X = Pos.X + Tile.X + 20.f * S;
	const FString What = R.TurnDir == 2 ? FString(TEXT("Destination")) : R.TurnDir == 0 ? FString(TEXT("Continue"))
		: FMath::Abs(R.TurnAngle) > 120.f ? FString(R.TurnDir > 0 ? TEXT("Sharp right") : TEXT("Sharp left"))
		: FString(R.TurnDir > 0 ? TEXT("Turn right") : TEXT("Turn left"));
	const FSlateFontInfo Big = Font("Black", 28.f * S);
	const FString D = Dist(R.TurnDist);
	Text(C, D, Big, FVector2f(X, Pos.Y + 10.f * S), FLinearColor::White);
	const FVector2f DS = Measure(D, Big);
	Text(C, What, Font("Bold", 18.f * S), FVector2f(X + DS.X + 14.f * S, Pos.Y + 20.f * S), FLinearColor(1, 1, 1, 0.9f));
	// destination, distance and time left
	FString Line = FString::Printf(TEXT("%s · %s"), *R.Name, *Dist(R.Remaining));
	if (PC->GetPlayMode() == EBlyskuchPlayMode::Driving)
	{
		const float Mins = R.Remaining / 1500.f / 60.f;   // ~55 km/h average
		Line += FString::Printf(TEXT(" · %d min"), FMath::Max(1, FMath::RoundToInt(Mins)));
	}
	Text(C, Line, Font("Regular", 14.f * S), FVector2f(X, Pos.Y + 58.f * S), FLinearColor(1, 1, 1, 0.72f));
}

void SBlyskuchIslandHUD::PaintSpeedo(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	const ABlyskuchCar* Car = PC ? PC->GetCar() : nullptr;
	if (!Car || PC->GetPlayMode() != EBlyskuchPlayMode::Driving)
	{
		return;
	}
	const float Kmh = FMath::Abs(Car->GetForwardSpeed()) * 0.036f;
	const FVector2f Ct(Size.X - 150.f * S, Size.Y - 130.f * S);
	const float R = 92.f * S;
	// dial: 0..200 km/h over 240 degrees
	auto AngleOf = [](float V) { return FMath::DegreesToRadians(150.f + FMath::Clamp(V / 200.f, 0.f, 1.f) * 240.f); };
	Box(C, Ct - FVector2f(R + 12.f * S), FVector2f((R + 12.f * S) * 2.f), FLinearColor(0.f, 0.f, 0.f, 0.45f), RoundedBrush());
	TArray<FVector2f> Arc, Lit;
	for (int32 i = 0; i <= 48; ++i)
	{
		const float V = 200.f * i / 48.f;
		const float A = AngleOf(V);
		const FVector2f P = Ct + FVector2f(FMath::Cos(A), FMath::Sin(A)) * R;
		Arc.Add(P);
		if (V <= Kmh) Lit.Add(P);
	}
	Polyline(C, Arc, FLinearColor(1, 1, 1, 0.18f), 6.f * S);
	if (Lit.Num() > 1) Polyline(C, Lit, Kmh > 150.f ? FLinearColor(1.f, 0.3f, 0.15f) : Volt, 6.f * S);
	for (int32 v = 0; v <= 200; v += 20)
	{
		const float A = AngleOf(float(v));
		const FVector2f D(FMath::Cos(A), FMath::Sin(A));
		Polyline(C, { Ct + D * (R - 16.f * S), Ct + D * (R - (v % 40 == 0 ? 26.f : 21.f) * S) }, FLinearColor(1, 1, 1, 0.6f), 2.f * S);
	}
	const FString V = FString::FromInt(FMath::RoundToInt(Kmh));
	TextCentered(C, V, Font("Black", 46.f * S), Ct.X, Ct.Y - 34.f * S, FLinearColor::White, true);
	TextCentered(C, TEXT("KM/H"), Font("Bold", 12.f * S, 220), Ct.X, Ct.Y + 20.f * S, FLinearColor(1, 1, 1, 0.65f));
	const TCHAR* Gear = Car->GetForwardSpeed() < -30.f ? TEXT("R") : Kmh < 1.f ? TEXT("N") : TEXT("D");
	TextCentered(C, Gear, Font("Black", 16.f * S), Ct.X, Ct.Y + 44.f * S, Volt);
}

void SBlyskuchIslandHUD::PaintPrompt(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	if (!PC || !PC->CanEnterCar())
	{
		return;
	}
	const FString Label = TEXT("Get in");
	const FSlateFontInfo F = Font("Bold", 16.f * S);
	const FVector2f TS = Measure(Label, F);
	const float W = 26.f * S + 10.f * S + TS.X + 28.f * S;
	const FVector2f Pos((Size.X - W) * 0.5f, Size.Y * 0.72f);
	Box(C, Pos - FVector2f(10.f * S, 8.f * S), FVector2f(W + 20.f * S, 42.f * S), Panel, RoundedBrush());
	const FVector2f Chip = PaintKeyChip(C, TEXT("E"), Pos, S, 1.f);
	Text(C, Label, F, FVector2f(Pos.X + Chip.X + 10.f * S, Pos.Y + 2.f * S), FLinearColor::White, true);
}

void SBlyskuchIslandHUD::PaintClock(FCtx& C, FVector2f Size, float S) const
{
	ABlyskuchIslandController* PC = Owner.Get();
	const ABlyskuchWeather* W = PC ? PC->GetWeather() : nullptr;
	if (!W || !PC->GetPawn())
	{
		return;
	}
	const float PW = 300.f * S;
	const FVector2f Pos(Size.X - PW - 43.f * S, 48.f * S);
	FString Clock = W->GetClockText();
	const FSlateFontInfo CF = Font("Black", 34.f * S);
	Text(C, Clock, CF, FVector2f(Pos.X + PW - Measure(Clock, CF).X - 4.f * S, Pos.Y - 6.f * S), FLinearColor::White, true);
	FString Date = W->GetDateText();
	if (W->GetTimeScale() > 1.01f) Date += FString::Printf(TEXT("  ·  time ×%.0f"), W->GetTimeScale());
	const FSlateFontInfo DF = Font("Bold", 13.f * S, 80);
	Text(C, Date, DF, FVector2f(Pos.X + PW - Measure(Date, DF).X - 4.f * S, Pos.Y + 42.f * S), FLinearColor(1, 1, 1, 0.8f), true);
}
