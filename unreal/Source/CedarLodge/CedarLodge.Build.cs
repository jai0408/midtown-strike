using UnrealBuildTool;

public class CedarLodge : ModuleRules
{
	public CedarLodge(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		// Compile each .cpp on its own: unity builds merge files differently per platform, so file-local helpers
		// with the same name (e.g. in CedarTouchOverlay.cpp and CedarMainMenu.cpp) broke only the Android build.
		bUseUnity = false;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "AIModule", "UMG" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Slate", "SlateCore", "NavigationSystem", "GameplayTasks", "AudioExtensions", "AnimationCore" });
	}
}
