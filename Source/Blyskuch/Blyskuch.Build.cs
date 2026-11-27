using UnrealBuildTool;

public class Blyskuch : ModuleRules
{
	public Blyskuch(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore", "Json", "JsonUtilities", "RHI", "RenderCore", "MediaAssets", "MoviePlayer", "ProceduralMeshComponent", "PhysicsCore" });
	}
}
