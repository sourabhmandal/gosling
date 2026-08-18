package tui

import "github.com/charmbracelet/lipgloss"

// UI Theme & Style definitions.
var (
	HeaderStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("14")) // Cyan

	HintStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("240")) // Muted gray

	UserLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("11")) // Yellow

	AILabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("10")) // Green

	SysLabelStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("13")) // Magenta

	ToolLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("12")) // Blue

	LineCountStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("3")) // Amber

	StatusStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("244")).
			Italic(true)

	InputBoxStyle = lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderTop(false). // Hand-drawn in renderInputTopBorder
			BorderForeground(lipgloss.Color("240"))

	ViewportBoxStyle = lipgloss.NewStyle()
)
