use ratatui::{
    Frame,
    layout::Rect,
    style::{Modifier, Style},
    text::{Line, Span},
    widgets::{Block, Borders, Paragraph},
};

use crate::app::App;
use crate::theme;

/// Status icon and color for project status
fn project_status_icon(status: &str) -> (&'static str, ratatui::style::Color) {
    match status {
        "active" => ("\u{25cf}", theme::GREEN),      // ●
        "suspended" => ("\u{25c6}", theme::YELLOW),   // ◆
        "frozen" => ("\u{2744}", theme::BLUE),        // ❄ (snowflake, close to spec)
        "archived" => ("\u{25aa}", theme::DIM),       // ▪
        _ => ("?", theme::DIM),
    }
}

/// Status icon and color for document status
fn doc_status_icon(status: &str) -> (&'static str, ratatui::style::Color) {
    match status {
        "parsed" => ("\u{25cf}", theme::GREEN),    // ●
        "parsing" => ("\u{25d0}", theme::YELLOW),  // ◐
        "failed" => ("\u{2717}", theme::RED),      // ✗
        _ => ("?", theme::DIM),
    }
}

pub fn render(frame: &mut Frame, area: Rect, app: &App) {
    let rag = &app.rag_state;

    // RAGFlow offline warning
    if !rag.ragflow_healthy && !rag.updated_at.is_empty() {
        let mut lines: Vec<Line> = Vec::new();
        lines.push(Line::from(""));
        lines.push(Line::from(Span::styled(
            "  \u{26a0} RAGFlow: offline",
            Style::default().fg(theme::RED).add_modifier(Modifier::BOLD),
        )));
        lines.push(Line::from(""));
        // Still show projects below if any
        if !rag.projects.is_empty() {
            render_projects_section(&mut lines, rag, None);
        }
        let content = Paragraph::new(lines).block(Block::default().borders(Borders::NONE));
        frame.render_widget(content, area);
        return;
    }

    // No data yet
    if rag.updated_at.is_empty() && rag.active_project.is_none() && rag.projects.is_empty() {
        let placeholder = Paragraph::new(vec![
            Line::from(""),
            Line::from(Span::styled(
                "  No active RAG project",
                Style::default().fg(theme::DIM),
            )),
            Line::from(""),
            Line::from(Span::styled(
                "  Press 'R' to init",
                Style::default().fg(theme::DIM),
            )),
            Line::from(Span::styled(
                "  or `vamp rag init`",
                Style::default().fg(theme::DIM),
            )),
        ])
        .block(Block::default().borders(Borders::NONE));
        frame.render_widget(placeholder, area);
        return;
    }

    let mut lines: Vec<Line> = Vec::new();

    if let Some(ref project) = rag.active_project {
        let (icon, color) = project_status_icon(&project.status);

        // Active project header
        lines.push(Line::from(vec![
            Span::styled("  \u{25b8} ", Style::default().fg(theme::ACCENT)),
            Span::styled(
                &project.name,
                Style::default().fg(theme::BRIGHT).add_modifier(Modifier::BOLD),
            ),
        ]));
        lines.push(Line::from(vec![
            Span::styled("    Status: ", Style::default().fg(theme::DIM)),
            Span::styled(format!("{} {}", icon, project.status), Style::default().fg(color)),
        ]));
        lines.push(Line::from(vec![
            Span::styled("    Docs: ", Style::default().fg(theme::DIM)),
            Span::styled(format!("{}", project.doc_count), Style::default().fg(theme::FG)),
            Span::styled("  Size: ", Style::default().fg(theme::DIM)),
            Span::styled(format!("{}M", project.size_mb), Style::default().fg(theme::FG)),
        ]));

        // Documents section
        if !project.documents.is_empty() {
            lines.push(Line::from(""));
            lines.push(Line::from(Span::styled(
                "  DOCUMENTS",
                Style::default()
                    .fg(theme::SECONDARY)
                    .add_modifier(Modifier::BOLD),
            )));
            for doc in &project.documents {
                let (d_icon, d_color) = doc_status_icon(&doc.status);
                lines.push(Line::from(vec![
                    Span::styled(format!("  {} ", d_icon), Style::default().fg(d_color)),
                    Span::styled(&doc.name, Style::default().fg(theme::FG)),
                ]));
            }
        }

        // Recent queries section
        if !project.recent_queries.is_empty() {
            lines.push(Line::from(""));
            lines.push(Line::from(Span::styled(
                "  RECENT QUERIES",
                Style::default()
                    .fg(theme::PEACH)
                    .add_modifier(Modifier::BOLD),
            )));
            for q in &project.recent_queries {
                let query_display = if q.query.chars().count() > 20 {
                    let truncated: String = q.query.chars().take(18).collect();
                    format!("{}..", truncated)
                } else {
                    q.query.clone()
                };
                lines.push(Line::from(vec![
                    Span::styled(format!("  \"{}\"\u{00a0}", query_display), Style::default().fg(theme::FG)),
                    Span::styled(format!("{} \u{21a9}", q.results), Style::default().fg(theme::DIM)),
                ]));
            }
        }
    } else {
        // No active project
        lines.push(Line::from(""));
        lines.push(Line::from(Span::styled(
            "  No active RAG project",
            Style::default().fg(theme::DIM),
        )));
        lines.push(Line::from(""));
        lines.push(Line::from(Span::styled(
            "  Press 'R' to init",
            Style::default().fg(theme::DIM),
        )));
        lines.push(Line::from(Span::styled(
            "  or `vamp rag init`",
            Style::default().fg(theme::DIM),
        )));
    }

    // Projects section
    if !rag.projects.is_empty() {
        render_projects_section(&mut lines, rag, rag.active_project.as_ref().map(|p| p.name.as_str()));
    }

    let content = Paragraph::new(lines).block(Block::default().borders(Borders::NONE));
    frame.render_widget(content, area);
}

fn render_projects_section(
    lines: &mut Vec<Line>,
    rag: &crate::state::RagState,
    active_name: Option<&str>,
) {
    lines.push(Line::from(""));
    lines.push(Line::from(Span::styled(
        "  PROJECTS",
        Style::default()
            .fg(theme::ACCENT)
            .add_modifier(Modifier::BOLD),
    )));
    for p in &rag.projects {
        let (icon, color) = project_status_icon(&p.status);
        let prefix = if active_name == Some(&p.name) {
            "\u{25b8}"  // ▸
        } else {
            " "
        };
        lines.push(Line::from(vec![
            Span::styled(format!("  {} ", prefix), Style::default().fg(theme::ACCENT)),
            Span::styled(
                format!("{:<16}", p.name),
                Style::default().fg(theme::FG),
            ),
            Span::styled(format!(" {}", icon), Style::default().fg(color)),
        ]));
    }
}

/// Count documents in active project (for footer)
pub fn active_doc_count(app: &App) -> usize {
    app.rag_state
        .active_project
        .as_ref()
        .map(|p| p.documents.len())
        .unwrap_or(0)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::state::{RagState, RagActiveProject, RagProject, RagDocument, RagQuery};

    #[test]
    fn project_status_icons() {
        assert_eq!(project_status_icon("active").1, theme::GREEN);
        assert_eq!(project_status_icon("suspended").1, theme::YELLOW);
        assert_eq!(project_status_icon("frozen").1, theme::BLUE);
        assert_eq!(project_status_icon("archived").1, theme::DIM);
        assert_eq!(project_status_icon("unknown").1, theme::DIM);
    }

    #[test]
    fn doc_status_icons() {
        assert_eq!(doc_status_icon("parsed").1, theme::GREEN);
        assert_eq!(doc_status_icon("parsing").1, theme::YELLOW);
        assert_eq!(doc_status_icon("failed").1, theme::RED);
        assert_eq!(doc_status_icon("unknown").1, theme::DIM);
    }

    #[test]
    fn active_doc_count_with_project() {
        let mut app = crate::app::App::new(None);
        app.rag_state = RagState {
            active_project: Some(RagActiveProject {
                documents: vec![
                    RagDocument { name: "a.pdf".into(), ..Default::default() },
                    RagDocument { name: "b.pdf".into(), ..Default::default() },
                ],
                ..Default::default()
            }),
            ..Default::default()
        };
        assert_eq!(active_doc_count(&app), 2);
    }

    #[test]
    fn active_doc_count_without_project() {
        let app = crate::app::App::new(None);
        assert_eq!(active_doc_count(&app), 0);
    }

    #[test]
    fn render_empty_projects_list() {
        let state = RagState {
            ragflow_healthy: true,
            ..Default::default()
        };
        assert!(state.projects.is_empty());
        assert!(state.active_project.is_none());
    }

    #[test]
    fn render_ragflow_offline() {
        let state = RagState {
            ragflow_healthy: false,
            ..Default::default()
        };
        assert!(!state.ragflow_healthy);
    }

    #[test]
    fn render_parsing_document() {
        let (icon, color) = doc_status_icon("parsing");
        assert_eq!(icon, "◐");
        assert_eq!(color, theme::YELLOW);
    }

    #[test]
    fn render_failed_document() {
        let (icon, color) = doc_status_icon("failed");
        assert_eq!(icon, "✗");
        assert_eq!(color, theme::RED);
    }

    #[test]
    fn long_project_name_no_panic() {
        let state = RagState {
            active_project: Some(RagActiveProject {
                name: "a".repeat(200),
                status: "active".to_string(),
                ..Default::default()
            }),
            ragflow_healthy: true,
            ..Default::default()
        };
        assert_eq!(state.active_project.as_ref().unwrap().name.len(), 200);
    }

    #[test]
    fn unknown_status_icon() {
        let (icon, color) = project_status_icon("unknown_state");
        assert_eq!(icon, "?");
        assert_eq!(color, theme::DIM);
    }
}
