package syscheck_test

import (
	"context"
	"testing"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
)

func TestExecScanner(t *testing.T) {
	scanner := infrasyscheck.NewExecScanner(2 * time.Second)

	cat := syscheck.Category{
		Title: "Test Category",
		Tools: []syscheck.ToolSpec{
			{Name: "Echo", Command: "echo", VersionArgs: []string{"test-version"}},
			{Name: "NonExistentBinary", Command: "non_existent_binary_xyz_123"},
		},
	}

	results := scanner.ScanCategory(context.Background(), cat)
	if len(results) != 2 {
		t.Fatalf("expected 2 results, got %d", len(results))
	}

	// Echo should be installed
	if !results[0].Installed {
		t.Errorf("expected echo to be installed, error: %s", results[0].Error)
	}

	// NonExistentBinary should not be installed
	if results[1].Installed {
		t.Errorf("expected non_existent_binary_xyz_123 to not be installed")
	}
}
