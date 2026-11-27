#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "BlyskuchMenuGameMode.generated.h"

/** Game mode for the front-end map: no pawn, just the menu controller. */
UCLASS()
class BLYSKUCH_API ABlyskuchMenuGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	ABlyskuchMenuGameMode();
};
