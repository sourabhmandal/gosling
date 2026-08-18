package session

import (
	"context"
	"fmt"
	"strings"

	"github.com/sambhavlabs/gosling/internal/application/agent"
	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
)

// SessionService coordinates user input, slash command execution, and agent interactions.
type SessionService struct {
	conversation    *conversation.Conversation
	commandRegistry *command.Registry
	agentHarness    *agent.HarnessService
}

// NewSessionService creates a new SessionService.
func NewSessionService(
	conv *conversation.Conversation,
	cmdRegistry *command.Registry,
	harness *agent.HarnessService,
) *SessionService {
	return &SessionService{
		conversation:    conv,
		commandRegistry: cmdRegistry,
		agentHarness:    harness,
	}
}

// Conversation returns the active conversation.
func (s *SessionService) Conversation() *conversation.Conversation {
	return s.conversation
}

// Autocomplete returns candidate suggestions for an input prefix.
func (s *SessionService) Autocomplete(prefix string) []string {
	if s.commandRegistry == nil {
		return nil
	}
	return s.commandRegistry.AutocompleteCandidates(prefix)
}

// IsSlashCommand returns true if the input begins with a slash command trigger.
func (s *SessionService) IsSlashCommand(input string) bool {
	trimmed := strings.TrimSpace(input)
	return strings.HasPrefix(trimmed, "/")
}

// ExecuteSlashCommand executes a registered slash command.
func (s *SessionService) ExecuteSlashCommand(ctx context.Context, input string) (string, error) {
	trimmed := strings.TrimSpace(input)
	parts := strings.Fields(trimmed)
	if len(parts) == 0 {
		return "", nil
	}

	cmdName := parts[0]
	args := parts[1:]

	cmd, found := s.commandRegistry.Get(cmdName)
	if !found {
		return "", fmt.Errorf("unknown command: %s (type /help for available commands)", cmdName)
	}

	var out strings.Builder
	execCtx := &command.ExecutionContext{
		Conversation: s.conversation,
		Output:       &out,
		Data:         make(map[string]any),
	}

	if err := cmd.Execute(ctx, execCtx, args); err != nil {
		return "", err
	}

	return out.String(), nil
}

// ProcessPrompt sends a prompt through the autonomous agent harness.
func (s *SessionService) ProcessPrompt(
	ctx context.Context,
	prompt string,
	listener agent.AgentEventListener,
) (*conversation.Message, error) {
	if s.agentHarness == nil {
		return nil, fmt.Errorf("agent harness is not configured")
	}

	return s.agentHarness.Run(ctx, s.conversation, prompt, listener)
}
