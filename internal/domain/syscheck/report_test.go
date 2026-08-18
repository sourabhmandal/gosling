package syscheck_test

import (
	"strings"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
)

func TestEnvironmentReport_Markdown(t *testing.T) {
	report := syscheck.NewEnvironmentReport("darwin", "arm64", "go1.26.0")

	res := []syscheck.CheckResult{
		{
			Tool:      syscheck.ToolSpec{Name: "Go", Command: "go"},
			Installed: true,
			Path:      "/usr/local/go/bin/go",
			Version:   "go version go1.26.0 darwin/arm64",
		},
		{
			Tool:      syscheck.ToolSpec{Name: "Rust", Command: "rustc"},
			Installed: false,
			Error:     "not found in PATH",
		},
	}

	report.AddCategoryResults("Languages", res)

	installed, total := report.Summary()
	if installed != 1 || total != 2 {
		t.Errorf("expected 1 installed of 2 total, got %d/%d", installed, total)
	}

	md := report.Markdown()
	if !strings.Contains(md, "# System Environment Check") {
		t.Errorf("expected markdown header")
	}
	if !strings.Contains(md, "1/2 tools detected") {
		t.Errorf("expected summary count in markdown, got:\n%s", md)
	}
	if !strings.Contains(md, "✅ Installed") || !strings.Contains(md, "❌ Not Found") {
		t.Errorf("expected status icons in markdown table, got:\n%s", md)
	}
}
