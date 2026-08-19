package builtin_test

import (
	"context"
	"strings"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/command"
	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	cmdinfra "github.com/sambhavlabs/gosling/internal/infrastructure/commands/builtin"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
)

func TestBuiltinCommandsExecution(t *testing.T) {
	reg := command.NewRegistry()
	scanner := infrasyscheck.NewExecScanner(0)
	cmdinfra.RegisterBuiltinCommands(reg, scanner, "")

	conv := conversation.NewConversation("test", "Test Session")
	ctx := context.Background()

	// 1. Test /repo_map
	repoCmd, ok := reg.Get("/repo_map")
	if !ok {
		t.Fatalf("expected /repo_map command")
	}
	var out strings.Builder
	execCtx := &command.ExecutionContext{
		Conversation: conv,
		Output:       &out,
	}
	if err := repoCmd.Execute(ctx, execCtx, nil); err != nil {
		t.Fatalf("error executing /repo_map: %v", err)
	}
	if !strings.Contains(out.String(), "Repository Map") {
		t.Errorf("expected repository map header in output, got: %s", out.String())
	}

	// 2. Test /grep_repo
	grepCmd, ok := reg.Get("/grep_repo")
	if !ok {
		t.Fatalf("expected /grep_repo command")
	}
	out.Reset()
	if err := grepCmd.Execute(ctx, execCtx, []string{"package"}); err != nil {
		t.Fatalf("error executing /grep_repo: %v", err)
	}
	if !strings.Contains(out.String(), "Grep results for 'package'") {
		t.Errorf("expected grep results in output, got: %s", out.String())
	}
}
