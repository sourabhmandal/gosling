package syscheck

import (
	"bytes"
	"context"
	"fmt"
	"os/exec"
	"runtime"
	"strings"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
)

// ExecScanner probes system tools using standard OS subprocess execution.
type ExecScanner struct {
	toolTimeout time.Duration
}

// NewExecScanner initializes a new ExecScanner.
func NewExecScanner(toolTimeout time.Duration) *ExecScanner {
	if toolTimeout <= 0 {
		toolTimeout = 3 * time.Second
	}
	return &ExecScanner{
		toolTimeout: toolTimeout,
	}
}

// ScanAll scans all provided tool categories and builds an EnvironmentReport.
func (s *ExecScanner) ScanAll(ctx context.Context, categories []syscheck.Category) *syscheck.EnvironmentReport {
	report := syscheck.NewEnvironmentReport(runtime.GOOS, runtime.GOARCH, runtime.Version())

	for _, cat := range categories {
		results := s.ScanCategory(ctx, cat)
		report.AddCategoryResults(cat.Title, results)
	}

	return report
}

// ScanCategory probes all tools within a specific category.
func (s *ExecScanner) ScanCategory(ctx context.Context, category syscheck.Category) []syscheck.CheckResult {
	results := make([]syscheck.CheckResult, 0, len(category.Tools))

	for _, tool := range category.Tools {
		select {
		case <-ctx.Done():
			results = append(results, syscheck.CheckResult{
				Tool:      tool,
				Installed: false,
				Error:     ctx.Err().Error(),
			})
			continue
		default:
		}

		res := s.checkTool(ctx, tool)
		results = append(results, res)
	}

	return results
}

func (s *ExecScanner) checkTool(parentCtx context.Context, t syscheck.ToolSpec) syscheck.CheckResult {
	res := syscheck.CheckResult{Tool: t}

	path, err := exec.LookPath(t.Command)
	if err != nil {
		res.Installed = false
		res.Error = "not found in PATH"
		return res
	}

	res.Installed = true
	res.Path = path

	if len(t.VersionArgs) == 0 {
		return res
	}

	ctx, cancel := context.WithTimeout(parentCtx, s.toolTimeout)
	defer cancel()

	cmd := exec.CommandContext(ctx, t.Command, t.VersionArgs...)
	var combinedBuf bytes.Buffer
	cmd.Stdout = &combinedBuf
	cmd.Stderr = &combinedBuf

	if err := cmd.Run(); err != nil {
		res.Version = "unknown"
		res.Error = fmt.Sprintf("version check failed: %v", err)
		return res
	}

	line := firstNonEmptyLine(combinedBuf.String())
	if line == "" {
		res.Version = "unknown"
		return res
	}

	res.Version = line
	return res
}

func firstNonEmptyLine(s string) string {
	for _, line := range strings.Split(s, "\n") {
		trimmed := strings.TrimSpace(line)
		if trimmed != "" {
			return trimmed
		}
	}
	return ""
}
