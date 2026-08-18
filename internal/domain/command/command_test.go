package command_test

import (
	"context"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/command"
)

type dummyCmd struct {
	name string
	desc string
}

func (d *dummyCmd) Name() string        { return d.name }
func (d *dummyCmd) Description() string { return d.desc }
func (d *dummyCmd) Execute(ctx context.Context, execCtx *command.ExecutionContext, args []string) error {
	return nil
}

func TestCommandRegistry(t *testing.T) {
	reg := command.NewRegistry()

	c1 := &dummyCmd{name: "/repo_map", desc: "Show repository structure"}
	c2 := &dummyCmd{name: "find_definition", desc: "Find symbol definition"} // test auto prepending /

	if err := reg.Register(c1); err != nil {
		t.Fatalf("unexpected error registering /repo_map: %v", err)
	}

	if err := reg.Register(c2); err != nil {
		t.Fatalf("unexpected error registering find_definition: %v", err)
	}

	// Lookup with or without slash
	cmd, ok := reg.Get("repo_map")
	if !ok || cmd.Name() != "/repo_map" {
		t.Errorf("expected to find /repo_map")
	}

	// Autocomplete
	matches := reg.AutocompleteCandidates("/find")
	if len(matches) != 1 || matches[0] != "/find_definition" {
		t.Errorf("expected [/find_definition], got %v", matches)
	}

	// Listing
	all := reg.List()
	if len(all) != 2 {
		t.Errorf("expected 2 commands, got %d", len(all))
	}
}
