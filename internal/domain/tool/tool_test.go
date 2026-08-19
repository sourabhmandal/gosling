package tool_test

import (
	"context"
	"errors"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/tool"
)

type mockTool struct {
	name string
}

func (m *mockTool) Name() string                 { return m.name }
func (m *mockTool) Description() string          { return "mock description" }
func (m *mockTool) Parameters() map[string]any   { return map[string]any{"type": "object"} }
func (m *mockTool) Execute(ctx context.Context, args string) (*tool.Result, error) {
	return tool.SuccessResult("mock output"), nil
}

func TestToolRegistry(t *testing.T) {
	registry := tool.NewRegistry()

	t1 := &mockTool{name: "tool_one"}
	t2 := &mockTool{name: "tool_two"}

	if err := registry.Register(t1); err != nil {
		t.Fatalf("unexpected error registering t1: %v", err)
	}

	if err := registry.Register(t2); err != nil {
		t.Fatalf("unexpected error registering t2: %v", err)
	}

	// Duplicate registration should fail with ErrToolAlreadyExists
	if err := registry.Register(t1); !errors.Is(err, tool.ErrToolAlreadyExists) {
		t.Errorf("expected ErrToolAlreadyExists, got %v", err)
	}

	// Lookup
	found, ok := registry.Get("tool_one")
	if !ok || found.Name() != "tool_one" {
		t.Errorf("failed to lookup tool_one")
	}

	// List
	all := registry.List()
	if len(all) != 2 {
		t.Errorf("expected 2 tools, got %d", len(all))
	}
}
