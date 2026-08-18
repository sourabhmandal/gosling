package builtin

import (
	"context"
	"fmt"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	"github.com/sambhavlabs/gosling/internal/domain/tool"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// SyscheckTool allows the assistant to probe the host environment.
type SyscheckTool struct {
	scanner    syscheck.Scanner
	reportPath string
}

// NewSyscheckTool creates a new SyscheckTool instance.
func NewSyscheckTool(scanner syscheck.Scanner, reportPath string) *SyscheckTool {
	return &SyscheckTool{
		scanner:    scanner,
		reportPath: reportPath,
	}
}

func (t *SyscheckTool) Name() string {
	return "syscheck"
}

func (t *SyscheckTool) Description() string {
	return "Inspects the system and detects installed programming languages, compilers, package managers, container engines, cloud CLIs, and terminal utilities."
}

func (t *SyscheckTool) Parameters() map[string]any {
	return map[string]any{
		"type":       "object",
		"properties": map[string]any{},
	}
}

func (t *SyscheckTool) Execute(ctx context.Context, args string) (*tool.Result, error) {
	categories := infrasyscheck.DefaultCategories()
	report := t.scanner.ScanAll(ctx, categories)

	md := report.Markdown()

	if t.reportPath != "" {
		_ = fsutil.WriteFile(t.reportPath, md)
	}

	installed, total := report.Summary()
	summary := fmt.Sprintf("System environment check complete: %d/%d tools detected.\n\n%s", installed, total, md)
	return tool.SuccessResult(summary), nil
}
