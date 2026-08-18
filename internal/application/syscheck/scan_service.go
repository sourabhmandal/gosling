package syscheck

import (
	"context"
	"fmt"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// ScanService orchestrates system environment diagnostics and report persistence.
type ScanService struct {
	scanner    syscheck.Scanner
	reportPath string
}

// NewScanService creates a new ScanService.
func NewScanService(scanner syscheck.Scanner, reportPath string) *ScanService {
	return &ScanService{
		scanner:    scanner,
		reportPath: reportPath,
	}
}

// Run executes the complete environment scan, writes the report file if configured, and returns the report.
func (s *ScanService) Run(ctx context.Context) (*syscheck.EnvironmentReport, error) {
	categories := infrasyscheck.DefaultCategories()
	report := s.scanner.ScanAll(ctx, categories)

	if s.reportPath != "" {
		md := report.Markdown()
		if err := fsutil.WriteFile(s.reportPath, md); err != nil {
			return report, fmt.Errorf("failed to save report to %s: %w", s.reportPath, err)
		}
	}

	return report, nil
}
