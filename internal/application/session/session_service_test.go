package session_test

import (
	"context"
	"strings"
	"testing"

	"github.com/sambhavlabs/gosling/internal/application/session"
	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	cmdinfra "github.com/sambhavlabs/gosling/internal/infrastructure/commands/builtin"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
)

func TestSessionService_SlashCommands(t *testing.T) {
	cmdRegistry := command.NewRegistry()
	scanner := infrasyscheck.NewExecScanner(0)
	cmdinfra.RegisterBuiltinCommands(cmdRegistry, scanner, "")

	conv := conversation.NewConversation("s1", "Session")
	svc := session.NewSessionService(conv, cmdRegistry, nil)

	if !svc.IsSlashCommand("/help") {
		t.Errorf("expected /help to be recognized as slash command")
	}
	if svc.IsSlashCommand("help me with sql") {
		t.Errorf("regular text should not be recognized as slash command")
	}

	out, err := svc.ExecuteSlashCommand(context.Background(), "/help")
	if err != nil {
		t.Fatalf("unexpected error executing /help: %v", err)
	}

	if !strings.Contains(out, "/help") || !strings.Contains(out, "/syscheck") {
		t.Errorf("expected /help output to list commands, got:\n%s", out)
	}

	// Test /clear command
	conv.AddMessage(conversation.Message{Role: conversation.RoleUser, Content: "Hello"})
	_, err = svc.ExecuteSlashCommand(context.Background(), "/clear")
	if err != nil {
		t.Fatalf("unexpected error executing /clear: %v", err)
	}
	if conv.Count() != 0 {
		t.Errorf("expected 0 messages after /clear, got %d", conv.Count())
	}
}
