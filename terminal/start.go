package terminal

import (
	"time"

	"github.com/sambhavlabs/gosling/internal/application/agent"
	"github.com/sambhavlabs/gosling/internal/application/session"
	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
	cmdinfra "github.com/sambhavlabs/gosling/internal/infrastructure/commands/builtin"
	"github.com/sambhavlabs/gosling/internal/infrastructure/provider/openai"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
	toolinfra "github.com/sambhavlabs/gosling/internal/infrastructure/tools/builtin"
	"github.com/sambhavlabs/gosling/internal/ui/tui"
	"github.com/sambhavlabs/gosling/pkg/config"
)

// StartTerminal initializes the modernized TUI model for backwards compatibility.
func StartTerminal(startMessage string, autocompleteCandidates []string) tui.Model {
	cfg := config.LoadFromEnv()

	scanner := infrasyscheck.NewExecScanner(3 * time.Second)
	toolRegistry := tool.NewRegistry()
	toolRegistry.MustRegister(toolinfra.NewSyscheckTool(scanner, cfg.SyscheckReportPath))
	toolRegistry.MustRegister(toolinfra.NewReadFileTool("."))
	toolRegistry.MustRegister(toolinfra.NewWriteFileTool("."))
	toolRegistry.MustRegister(toolinfra.NewExecCommandTool(".", 60*time.Second))

	cmdRegistry := command.NewRegistry()
	cmdinfra.RegisterBuiltinCommands(cmdRegistry, scanner, cfg.SyscheckReportPath)

	llmProvider := openai.NewClient(cfg.BaseURL, cfg.APIKey)
	agentHarness := agent.NewHarnessService(llmProvider, toolRegistry, agent.HarnessConfig{
		Model:         cfg.Model,
		Temperature:   cfg.Temperature,
		MaxIterations: cfg.MaxIterations,
	})

	conv := conversation.NewConversation("session-legacy", "Gosling Terminal")
	if startMessage != "" {
		conv.AddMessage(conversation.Message{
			Role:      conversation.RoleSystem,
			Content:   startMessage,
			CreatedAt: time.Now(),
		})
	}

	sessionService := session.NewSessionService(conv, cmdRegistry, agentHarness)
	return tui.NewModel(sessionService)
}
