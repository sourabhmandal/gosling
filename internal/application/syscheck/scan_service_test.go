package syscheck_test

import (
	"context"
	"path/filepath"
	"testing"

	appsyscheck "github.com/sambhavlabs/gosling/internal/application/syscheck"
	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

type mockScanner struct{}

func (m *mockScanner) ScanCategory(ctx context.Context, category syscheck.Category) []syscheck.CheckResult {
	return []syscheck.CheckResult{
		{
			Tool:      syscheck.ToolSpec{Name: "MockTool", Command: "mock"},
			Installed: true,
			Path:      "/bin/mock",
			Version:   "1.0.0",
		},
	}
}

func (m *mockScanner) ScanAll(ctx context.Context, categories []syscheck.Category) *syscheck.EnvironmentReport {
	report := syscheck.NewEnvironmentReport("darwin", "arm64", "go1.26.0")
	for _, c := range categories {
		report.AddCategoryResults(c.Title, m.ScanCategory(ctx, c))
	}
	return report
}

func TestScanService(t *testing.T) {
	tempDir := t.TempDir()
	reportFile := filepath.Join(tempDir, "context", "report.md")

	svc := appsyscheck.NewScanService(&mockScanner{}, reportFile)

	report, err := svc.Run(context.Background())
	if err != nil {
		t.Fatalf("unexpected error running scan service: %v", err)
	}

	installed, _ := report.Summary()
	if installed == 0 {
		t.Errorf("expected installed tools in mock scan report")
	}

	if !fsutil.FileExists(reportFile) {
		t.Errorf("expected report file to be written to %s", reportFile)
	}
}
