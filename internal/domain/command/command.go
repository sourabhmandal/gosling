package command

import (
	"context"
	"strings"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
)

// ExecutionContext provides contextual dependencies to a slash command.
type ExecutionContext struct {
	Conversation *conversation.Conversation
	Output       *strings.Builder
	Data         map[string]any
}

// Command is the domain interface for REPL slash commands (e.g. /help, /clear, /syscheck, /exit).
type Command interface {
	// Name returns the slash command prefix (e.g., "/help", "/syscheck").
	Name() string
	// Description explains what the command does.
	Description() string
	// Execute performs the command action.
	Execute(ctx context.Context, execCtx *ExecutionContext, args []string) error
}
