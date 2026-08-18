package syscheck

import (
	"fmt"
	"sort"
	"strings"
	"time"
)

// EnvironmentReport represents the complete system probe result.
type EnvironmentReport struct {
	GeneratedAt time.Time                `json:"generated_at"`
	OS          string                   `json:"os"`
	Arch        string                   `json:"arch"`
	GoVersion   string                   `json:"go_version"`
	Results     map[string][]CheckResult `json:"results"`
	Categories  []string                 `json:"categories"`
}

// NewEnvironmentReport creates an initialized EnvironmentReport.
func NewEnvironmentReport(osName, arch, goVer string) *EnvironmentReport {
	return &EnvironmentReport{
		GeneratedAt: time.Now(),
		OS:          osName,
		Arch:        arch,
		GoVersion:   goVer,
		Results:     make(map[string][]CheckResult),
		Categories:  make([]string, 0),
	}
}

// AddCategoryResults records findings for a category.
func (r *EnvironmentReport) AddCategoryResults(category string, results []CheckResult) {
	if _, exists := r.Results[category]; !exists {
		r.Categories = append(r.Categories, category)
	}
	r.Results[category] = results
}

// Summary returns the count of installed and total tools detected.
func (r *EnvironmentReport) Summary() (installed, total int) {
	for _, results := range r.Results {
		for _, res := range results {
			total++
			if res.Installed {
				installed++
			}
		}
	}
	return installed, total
}

// Markdown formats the report into a structured GitHub-flavored Markdown document.
func (r *EnvironmentReport) Markdown() string {
	var b strings.Builder

	b.WriteString("# System Environment Check\n\n")
	b.WriteString(fmt.Sprintf("- **Generated:** %s\n", r.GeneratedAt.Format(time.RFC1123)))
	b.WriteString(fmt.Sprintf("- **OS/Arch:** %s/%s\n", r.OS, r.Arch))
	b.WriteString(fmt.Sprintf("- **Go Version (runtime):** %s\n\n", r.GoVersion))

	installed, total := r.Summary()
	b.WriteString(fmt.Sprintf("**Summary:** %d/%d tools detected\n\n", installed, total))
	b.WriteString("---\n\n")

	for _, cat := range r.Categories {
		rows := r.Results[cat]
		if len(rows) == 0 {
			continue
		}

		b.WriteString(fmt.Sprintf("## %s\n\n", cat))
		b.WriteString("| Tool | Status | Version | Path |\n")
		b.WriteString("|------|--------|---------|------|\n")

		sortedRows := make([]CheckResult, len(rows))
		copy(sortedRows, rows)
		sort.Slice(sortedRows, func(i, j int) bool {
			return sortedRows[i].Tool.Name < sortedRows[j].Tool.Name
		})

		for _, item := range sortedRows {
			status := "❌ Not Found"
			version := "-"
			path := "-"

			if item.Installed {
				status = "✅ Installed"
				path = item.Path
				if item.Version != "" {
					version = escapePipe(item.Version)
				} else {
					version = "unknown"
				}
			}

			b.WriteString(fmt.Sprintf("| %s | %s | %s | `%s` |\n",
				item.Tool.Name, status, version, path))
		}
		b.WriteString("\n")
	}

	return b.String()
}

func escapePipe(s string) string {
	return strings.ReplaceAll(s, "|", "\\|")
}
