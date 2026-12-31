package id.qpeo.local;
public class ProviderDestinationTest {
    public static void main(String[] args){
        assert "com.anthropic.claude".equals(ProviderDestination.appPackage("claude"));
        assert "com.openai.chatgpt".equals(ProviderDestination.appPackage("chatgpt"));
        assert "com.google.android.apps.bard".equals(ProviderDestination.appPackage("gemini"));
        assert "https://claude.ai/new".equals(ProviderDestination.webChat("claude"));
        assert "https://chatgpt.com/".equals(ProviderDestination.webChat("chatgpt"));
        assert "https://gemini.google.com/app".equals(ProviderDestination.webChat("gemini"));
        assert ProviderDestination.appPackage("custom")==null;
        assert ProviderDestination.webChat("custom")==null;
        assert ProviderDestination.appPackage("unrecognized")==null;
        assert ProviderDestination.isAiPackage("com.openai.chatgpt");
        assert !ProviderDestination.isAiPackage("com.android.chrome");
        System.out.println("Provider destination policy: PASS");
    }
}
