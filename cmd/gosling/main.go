package main

import (
	"fmt"
	"os"
	"time"

	tea "github.com/charmbracelet/bubbletea"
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

func main() {
	cfg := config.LoadFromEnv()

	// 1. Initialize System Scanner
	scanner := infrasyscheck.NewExecScanner(3 * time.Second)

	// 2. Initialize Tool Registry and register built-in developer tools
	toolRegistry := tool.NewRegistry()
	toolRegistry.MustRegister(toolinfra.NewSyscheckTool(scanner, cfg.SyscheckReportPath))
	toolRegistry.MustRegister(toolinfra.NewReadFileTool("."))
	toolRegistry.MustRegister(toolinfra.NewWriteFileTool("."))
	toolRegistry.MustRegister(toolinfra.NewExecCommandTool(".", 60*time.Second))

	// 3. Initialize Slash Command Registry
	cmdRegistry := command.NewRegistry()
	cmdinfra.RegisterBuiltinCommands(cmdRegistry, scanner, cfg.SyscheckReportPath)

	// 4. Initialize LLM Provider (OpenAI / LM Studio / Ollama compatible)
	llmProvider := openai.NewClient(cfg.BaseURL, cfg.APIKey)

	// 5. Initialize Autonomous Agent Harness
	harnessConfig := agent.HarnessConfig{
		Model:         cfg.Model,
		Temperature:   cfg.Temperature,
		MaxIterations: cfg.MaxIterations,
	}
	agentHarness := agent.NewHarnessService(llmProvider, toolRegistry, harnessConfig)

	// 6. Initialize Conversation Session
	conv := conversation.NewConversation("session-1", "Gosling Active Session")
	sysMsg, _ := conversation.NewSystemMessage("sys-init", cfg.SystemPrompt)
	conv.AddMessage(sysMsg)
	conv.AddMessage(conversation.Message{
		Role:      conversation.RoleSystem,
		Content:   tui.StartupHelpText,
		CreatedAt: time.Now(),
	})

	// 7. Initialize Application Session Service
	sessionService := session.NewSessionService(conv, cmdRegistry, agentHarness)

	// 8. Start Bubble Tea TUI
	model := tui.NewModel(sessionService)
	p := tea.NewProgram(model, tea.WithAltScreen(), tea.WithMouseCellMotion())

	if _, err := p.Run(); err != nil {
		fmt.Fprintf(os.Stderr, "Error running Gosling: %v\n", err)
		os.Exit(1)
	}
}
