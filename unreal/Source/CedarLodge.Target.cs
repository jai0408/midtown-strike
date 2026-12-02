using UnrealBuildTool;

public class CedarLodgeTarget : TargetRules
{
	public CedarLodgeTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("CedarLodge");
	}
}
