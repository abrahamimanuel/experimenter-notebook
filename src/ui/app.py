"""Experimenters' Notebook - NiceGUI interface.

Run with: .venv\\Scripts\\python -m src.ui.app [folder]
The default folder is ``notebook``.
"""

import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from nicegui import app, ui

from src.domain.errors import (
    CycleDetectedError,
    InvalidStateError,
    StorageError,
    ValidationError,
)
from src.domain.models import Attachment, NodeStatus, SearchCondition, SearchFilter, Value
from src.domain.node import ExperimentNode
from src.domain.repository import NodeStorageRepository
from src.domain.service import NotebookService

STATUS_COLOURS = {
    NodeStatus.PLANNED: "#E6E8EC",
    NodeStatus.IN_PROGRESS: "#BBD9F7",
    NodeStatus.COMPLETED: "#C2E7BC",
    NodeStatus.ABANDONED: "#F8C8C0",
}

# The darker ink of each status: node borders, legend and the stamp.
STATUS_INK = {
    NodeStatus.PLANNED: "#5B6472",
    NodeStatus.IN_PROGRESS: "#1D5FA8",
    NodeStatus.COMPLETED: "#2B7A3D",
    NodeStatus.ABANDONED: "#B3382C",
}

_INK = "#17324A"
_HANDWRITING = '"Segoe Print", "Bradley Hand", "Comic Sans MS", cursive'

# The fixed seed keeps the hand-drawn lines the same after every redraw.
_GRAPH_CONFIG = {
    "look": "handDrawn",
    "handDrawnSeed": 7,
    "theme": "base",
    "themeVariables": {
        "fontFamily": _HANDWRITING,
        "fontSize": "19px",
        "primaryTextColor": _INK,
        "lineColor": _INK,
    },
    # Keep the real size. _PAN_ZOOM_JS moves and zooms the graph.
    "flowchart": {"useMaxWidth": False, "nodeSpacing": 60, "rankSpacing": 65, "padding": 18},
}

# A cutting mat with sheets of paper on it. Only fonts of the computer are used.
_STYLE = """
:root {
  --ink: #17324A; --mat: #1F4F47; --paper: #FDFDF9; --rule: #D5E3DC;
  --margin: #D9655B; --marker: #FFE25A;
  --hand: "Segoe Print", "Bradley Hand", "Comic Sans MS", cursive;
  --label: Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif;
  --mono: Consolas, Menlo, monospace;
}
body {
  color: var(--ink); font-family: var(--label); background-color: var(--mat);
  background-image:
    linear-gradient(rgba(255,255,255,.13) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,.13) 1px, transparent 1px),
    linear-gradient(rgba(255,255,255,.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,.05) 1px, transparent 1px);
  background-size: 120px 120px, 120px 120px, 24px 24px, 24px 24px;
}
.q-btn { text-transform: none; font-weight: 600; letter-spacing: 0; border-radius: 4px; }
.q-btn:focus-visible, .q-link:focus-visible { outline: 3px solid var(--marker); outline-offset: 2px; }

.nb-header { background: var(--mat); padding: 14px 24px; box-shadow: 0 2px 10px rgba(0,0,0,.3); }
.nb-cover {
  font-family: var(--hand); font-size: 22px; font-weight: 700; line-height: 1.3;
  color: var(--ink); background: var(--paper); padding: 6px 22px;
  border: 2px solid var(--ink); outline: 4px solid var(--paper); border-radius: 2px;
  transform: rotate(-1deg);
}
.nb-new.q-btn { background: var(--marker); color: var(--ink); }

.nb-sheet {
  background-color: var(--paper); border-radius: 3px; padding: 20px 22px;
  box-shadow: 0 1px 2px rgba(0,0,0,.35), 0 10px 24px rgba(0,0,0,.28);
}
.nb-card { border-top: 4px solid var(--margin); padding: 8px 22px 14px; }
.nb-grid {
  background-image:
    linear-gradient(var(--rule) 1px, transparent 1px),
    linear-gradient(90deg, var(--rule) 1px, transparent 1px);
  background-size: 20px 20px;
}
.nb-page {
  width: min(860px, 94vw); max-width: 94vw !important; max-height: calc(100vh - 48px);
  overflow-y: auto; flex-wrap: nowrap; padding-left: 66px;
  background-image:
    radial-gradient(circle at 22px 60px, #4A5F5A 8px, transparent 9px),
    linear-gradient(90deg, transparent 48px, var(--margin) 48px, var(--margin) 50px, transparent 50px);
  background-size: 48px 150px, 100% 100%; background-repeat: repeat-y, no-repeat;
  background-attachment: local;
}

.nb-viewport {
  position: relative; overflow: hidden; width: 100%; height: max(440px, calc(100vh - 390px));
  cursor: grab; touch-action: none; user-select: none;
}
.nb-viewport.nb-dragging, .nb-viewport.nb-dragging * { cursor: grabbing !important; }
.nb-graph { position: absolute; left: 0; top: 0; width: max-content; transform-origin: 0 0; }
.nb-graph svg { display: block; max-width: none; }
.nb-zoom-level { font-family: var(--mono); font-size: 14px; width: 44px; text-align: center; }
.nb-swatch { width: 18px; height: 14px; border: 2px solid; border-radius: 5px 3px 6px 2px; }
.nb-arrow { position: relative; width: 30px; border-top: 2px solid var(--ink); margin-right: 5px; }
.nb-arrow::after {
  content: ""; position: absolute; right: -7px; top: -6px;
  border: 5px solid transparent; border-left: 8px solid var(--ink); border-right: 0;
}
.nb-empty { font-family: var(--hand); font-size: 20px; padding: 48px 0; text-align: center; }
.nb-index { max-height: 112px; overflow-y: auto; }
.nb-match.q-btn { color: var(--ink) !important; font-weight: 400; }
.nb-match .nicegui-label, .nb-match .q-btn__content { text-align: left; }
.nb-marked {
  background: linear-gradient(transparent 15%, var(--marker) 15%, var(--marker) 88%, transparent 88%);
  padding: 0 4px;
}

.nb-close.q-btn { position: sticky; top: 0; z-index: 1; background: var(--paper); }
.nb-title { font-family: var(--hand); font-size: 28px; font-weight: 700; line-height: 1.45; }
.nb-stamp {
  border: 3px double; border-radius: 4px; padding: 3px 12px; transform: rotate(-4deg);
  font-family: var(--mono); font-size: 16px; font-weight: 700; letter-spacing: 1.5px;
  white-space: nowrap;
}
.nb-meta { font-size: 13px; color: #4C5D6C; }
.nb-hand { font-family: var(--hand); font-size: 15px; line-height: 1.8; }
.nb-heading { font-size: 15px; font-weight: 700; border-bottom: 2px solid var(--ink); width: 100%; }
.nb-none { font-size: 14px; color: #5A6875; }
.nb-value { font-family: var(--mono); font-size: 14px; }
.nb-columns { display: grid; width: 100%; gap: 24px; align-items: start;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); }
.nb-tape.q-btn {
  background: rgba(255, 226, 90, .55) !important; color: var(--ink) !important;
  border-radius: 1px; padding: 4px 12px;
}
.nb-chip { background: var(--marker); border-radius: 3px; padding: 2px 4px 2px 10px; }
.q-dialog .q-card { border-top: 6px solid var(--margin); border-radius: 3px; background: var(--paper); }
.nb-dialog-title { font-family: var(--hand); font-size: 19px; font-weight: 700; }
"""

# Moves and zooms the display of the graph. The boxes keep their place in the graph.
_PAN_ZOOM_JS = """
(() => {
  const view = document.querySelector('.nb-viewport');
  const graph = view.querySelector('.nb-graph');
  const level = document.querySelector('.nb-zoom-level');
  let x = 0, y = 0, scale = 1;
  let placed = false;   // the first graph was put in the middle
  let wanted = null;    // the experiment that must stay in view until the user moves
  let drag = null, moved = false;
  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

  function draw() {     // a part of the graph always stays visible
    x = clamp(x, 80 - graph.offsetWidth * scale, view.clientWidth - 80);
    y = clamp(y, 80 - graph.offsetHeight * scale, view.clientHeight - 80);
    graph.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
    level.textContent = Math.round(scale * 100) + '%';
  }
  function zoom(factor, atX = view.clientWidth / 2, atY = view.clientHeight / 2) {
    const next = clamp(scale * factor, 0.1, 4);
    x = atX - (atX - x) * next / scale;
    y = atY - (atY - y) * next / scale;
    scale = next;
    draw();
  }
  function fit(smallest) {
    const width = graph.offsetWidth, height = graph.offsetHeight;
    if (!width || !height || !view.clientWidth) return false;
    scale = clamp(Math.min(view.clientWidth / width, view.clientHeight / height), smallest, 1.2);
    x = (view.clientWidth - width * scale) / 2;
    y = Math.max(0, (view.clientHeight - height * scale) / 2);
    draw();
    if (width * scale > view.clientWidth) {   // too wide: start at the baseline on top
      const tops = [...graph.querySelectorAll('.node')].map(node => node.getBoundingClientRect());
      const top = tops.reduce((a, b) => (b.top < a.top ? b : a));
      x += view.getBoundingClientRect().left + view.clientWidth / 2 - (top.left + top.right) / 2;
      draw();
    }
    return true;
  }
  function reveal(id) {
    const node = graph.querySelector(`[id*="-n${id}-"]`);
    if (!node) return;
    const box = node.getBoundingClientRect(), area = view.getBoundingClientRect();
    if (box.left >= area.left && box.right <= area.right
        && box.top >= area.top && box.bottom <= area.bottom) return;
    x += (area.left + area.right - box.left - box.right) / 2;
    y += (area.top + area.bottom - box.top - box.bottom) / 2;
    draw();
  }
  function onChange() {
    if (!graph.querySelector('.node')) return;
    if (!placed) placed = fit(0.6);
    if (wanted) reveal(wanted);
  }
  new MutationObserver(onChange).observe(graph, { childList: true });
  new ResizeObserver(onChange).observe(view);

  view.addEventListener('wheel', event => {
    event.preventDefault();
    wanted = null;
    const area = view.getBoundingClientRect();
    const pixels = event.deltaMode === 1 ? event.deltaY * 33 : event.deltaY;
    zoom(Math.exp(-pixels * 0.0015), event.clientX - area.left, event.clientY - area.top);
  }, { passive: false });
  view.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    drag = { id: event.pointerId, left: event.clientX - x, top: event.clientY - y,
             startX: event.clientX, startY: event.clientY };
    moved = false;
  });
  view.addEventListener('pointermove', event => {
    if (!drag || event.pointerId !== drag.id) return;
    if (!event.buttons) { drag = null; return; }
    if (!moved) {
      if (Math.hypot(event.clientX - drag.startX, event.clientY - drag.startY) < 5) return;
      moved = true;
      wanted = null;
      view.setPointerCapture(event.pointerId);
      view.classList.add('nb-dragging');
    }
    x = event.clientX - drag.left;
    y = event.clientY - drag.top;
    draw();
  });
  for (const name of ['pointerup', 'pointercancel']) {
    view.addEventListener(name, () => { drag = null; view.classList.remove('nb-dragging'); });
  }
  view.addEventListener('click', event => {   // the end of a drag is not a click on a box
    if (moved) event.stopPropagation();
    moved = false;
  }, true);

  window.nbView = {
    zoom: factor => { wanted = null; zoom(factor); },
    fit: () => { wanted = null; fit(0.1); },
    reveal: id => { wanted = id; reveal(id); },
  };
  onChange();
})();
"""

# Characters with a meaning in Mermaid or HTML become Mermaid character codes.
_ESCAPE_TABLE = str.maketrans({
    "&": "#38;",
    "<": "#60;",
    ">": "#62;",
    '"': "#34;",
    "'": "#39;",
    "#": "#35;",
    "[": "#91;",
    "]": "#93;",
    "`": "#96;",
    "$": "#36;",
    "\\": "#92;",
    ":": "#58;",
    "\n": " ",
    "\r": " ",
    "\t": " ",
})

_DOMAIN_ERRORS = (ValidationError, InvalidStateError, CycleDetectedError, StorageError)

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Shared by every browser tab. Everything else belongs to one tab, see _page().
service: NotebookService | None = None
open_error: StorageError | None = None
closed_error: StorageError | None = None


def _page() -> SimpleNamespace:
    """Return the state and the UI elements of the current browser tab."""
    return app.storage.client["page"]


# ---------------------------------------------------------------- text helpers


def _escape_mermaid(text: str) -> str:
    return text.translate(_ESCAPE_TABLE)


def _value_to_str(value: Value | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _clean_target(text: str) -> str:
    """Remove the quotes that "Copy as path" in Windows puts around a file path."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] == '"':
        return text[1:-1].strip()
    return text


# --------------------------------------------------------------------- errors


def _notify(message: str, kind: str) -> None:
    """Show a message. It replaces the previous one, so messages can't pile up over the page."""
    page = _page()
    if page.message is not None and not page.message.is_deleted:
        page.message.dismiss()
    page.message = ui.notification(
        message, type=kind, position="top", multi_line=True, classes="whitespace-pre-line"
    )


def _notify_error(error: Exception) -> None:
    lines = [str(error)]
    if isinstance(error, StorageError):
        lines.extend(path for path in error.paths if path not in lines[0])
    _notify("\n".join(lines), "negative")


def _attempt(action: Callable[[], Any]) -> Any:
    """Run a service call. Show a domain error and return None if it fails."""
    try:
        return action()
    except _DOMAIN_ERRORS as error:
        _notify_error(error)
        return None


def _notebook_closed() -> bool:
    try:
        service.get_nodes()
        return False
    except InvalidStateError:
        return True


def _render_problem(heading: str, message: str, paths: list[str]) -> None:
    with ui.column().classes("w-full items-center gap-3 nb-sheet nb-card"):
        ui.label(heading).classes("nb-title text-red-800 text-center")
        ui.label(message).classes("text-red-800 break-words text-center")
        if paths:
            ui.label("Problem files:").classes("font-medium")
            for path in paths:
                ui.label(path).classes("font-mono text-sm break-all")


def _render_closed() -> None:
    _render_problem(
        "The notebook was closed",
        "A delete failed and not every file could be put back. "
        "Your experiments are still in the notebook folder. "
        "Close the app and start it again to continue.",
        closed_error.paths if closed_error is not None else [],
    )


def _show_closed() -> None:
    """Replace the page, because the notebook can't be used any more."""
    page = _page()
    page.new_button.set_visibility(False)
    page.root.clear()
    with page.root:
        _render_closed()


# ---------------------------------------------------------------------- graph


def _status_class(status: NodeStatus) -> str:
    return f"nb-{status.value}"


def _graph_style() -> str:
    """Colour the boxes by status.

    Of a hand-drawn box, the first path is the filling (thick crayon lines)
    and the last one is the border.
    """
    rules = []
    for status, colour in STATUS_COLOURS.items():
        box = f".nb-graph .{_status_class(status)} .label-container path"
        rules.append(
            f"{box}:first-child {{ fill: none !important; stroke: {colour} !important;"
            " stroke-width: 6px !important; }"
        )
        rules.append(
            f"{box}:last-child {{ fill: none !important; stroke: {STATUS_INK[status]} !important;"
            " stroke-width: 2px !important; }"
        )
    rules.append(
        ".nb-graph .nb-highlighted.node .label-container path:last-child"
        f" {{ stroke: {_INK} !important; stroke-width: 5px !important; }}"
    )
    return "\n".join(rules)


def _node_label(node: ExperimentNode) -> str:
    title = _escape_mermaid(node.title)
    if node.results:
        name, value = next(iter(node.results.items()))
        return f"{title}<br/>{_escape_mermaid(f'{name}: {_value_to_str(value)}')}"
    return title


def _build_mermaid(nodes: list[ExperimentNode], highlighted: set[str]) -> str:
    lines = ["graph TD"]
    for node in nodes:
        lines.append(f'n{node.node_id}["{_node_label(node)}"]')
    for node in nodes:
        for parent_id in node.parent_ids:
            arrow = "-->" if parent_id == node.primary_parent_id else "-.->"
            lines.append(f"n{parent_id} {arrow} n{node.node_id}")
    for node in nodes:
        # NiceGUI only makes boxes with the class "node" clickable. Hand-drawn ones don't have it.
        lines.append(f"class n{node.node_id} node")
        lines.append(f"class n{node.node_id} {_status_class(node.status)}")
        if node.node_id in highlighted:
            lines.append(f"class n{node.node_id} nb-highlighted")
    return "\n".join(lines)


def _set_graph(nodes: list[ExperimentNode], highlighted: set[str]) -> None:
    page = _page()
    page.empty.set_visibility(not nodes)
    page.viewport.set_visibility(bool(nodes))
    if nodes:
        page.graph.set_content(_build_mermaid(nodes, highlighted))


def _render_legend() -> None:
    with ui.row().classes("items-center gap-3 flex-wrap"):
        for status, colour in STATUS_COLOURS.items():
            with ui.row().classes("items-center gap-1"):
                ui.element("div").classes("nb-swatch").style(
                    f"background:{colour};border-color:{STATUS_INK[status]}"
                )
                ui.label(status.value).classes("text-xs")
        for line, text in (("solid", "Primary parent"), ("dotted", "Extra parent")):
            with ui.row().classes("items-center gap-2"):
                ui.element("div").classes("nb-arrow").style(f"border-top-style:{line}")
                ui.label(text).classes("text-xs")


# -------------------------------------------------------------------- refresh


def _in_created_order(nodes: list[ExperimentNode]) -> list[ExperimentNode]:
    return sorted(nodes, key=lambda node: node.created_at)


def _current_filter() -> SearchFilter:
    page = _page()
    return SearchFilter(
        keyword=(page.keyword.value or "").strip(),
        statuses=tuple(NodeStatus(value) for value in page.statuses.value or []),
        conditions=tuple(page.conditions),
    )


def _set_dropdown(nodes: list[ExperimentNode]) -> None:
    page = _page()
    options = {node.node_id: node.title for node in nodes}
    page.dropdown.set_options(
        options, value=page.selected_id if page.selected_id in options else None
    )


def _set_matches(matches: list[ExperimentNode], marked: bool) -> None:
    page = _page()
    page.matches_label.text = "1 match" if len(matches) == 1 else f"{len(matches)} matches"
    page.matches.clear()
    with page.matches:
        for node in matches:
            with ui.button(on_click=lambda node_id=node.node_id: _select(node_id)).props(
                "flat align=left dense"
            ).classes("nb-match"):
                ui.label(node.title).classes("break-all nb-marked" if marked else "break-all")


def _show_search(nodes: list[ExperimentNode]) -> None:
    """UC-05: List the matches and highlight them on the graph."""
    search_filter = _current_filter()
    matches = _in_created_order(service.search(search_filter))
    no_filter = search_filter == SearchFilter()
    _set_graph(nodes, set() if no_filter else {node.node_id for node in matches})
    _set_matches(matches, marked=not no_filter)


def _refresh(detail: bool = True) -> None:
    """Load the experiments again and redraw the page.

    Everything runs inside the root element, because redrawing the detail
    deletes the button that was clicked.
    """
    page = _page()
    if page.refreshing:
        return
    page.refreshing = True
    try:
        with page.root:
            nodes = _in_created_order(service.get_nodes())
            _show_search(nodes)
            if detail:
                _set_detail(nodes)
                _set_dropdown(nodes)
    except InvalidStateError:
        _show_closed()
    finally:
        page.refreshing = False


# --------------------------------------------------------------------- detail


def _select(node_id: str | None) -> None:
    """UC-04: Show the detail of the chosen experiment."""
    _page().selected_id = node_id
    _refresh()


def _on_detail_change(event: Any) -> None:
    """UC-04: Forget the chosen experiment when the researcher closes its detail."""
    if not event.value and not _page().refreshing:
        _select(None)


def _on_node_click(event: Any) -> None:
    """UC-04: Open the clicked node of the graph."""
    _select(event.node_id.removeprefix("n"))


def _on_dropdown_change(event: Any) -> None:
    """UC-04: Open the experiment picked from the dropdown."""
    if not _page().refreshing:
        _select(event.value)


def _set_detail(nodes: list[ExperimentNode]) -> None:
    page = _page()
    titles = {node.node_id: node.title for node in nodes}
    if page.selected_id not in titles:
        page.selected_id = None
    if page.selected_id is None:
        page.detail_dialog.close()
        return
    page.detail.clear()
    with page.detail:
        _render_detail(service.get_node(page.selected_id), titles)
    page.detail_dialog.open()
    _reveal(page.selected_id)


def _reveal(node_id: str) -> None:
    """Move the display only if the box of this experiment is out of view."""
    ui.run_javascript(f"window.nbView?.reveal('{node_id}')")


def _show_on_graph(node_id: str) -> None:
    """Close the detail and show a new experiment on the graph."""
    page = _page()
    with page.root:
        _select(None)
        _reveal(node_id)


def _render_detail(node: ExperimentNode, titles: dict[str, str]) -> None:
    with ui.row().classes("w-full items-start justify-between gap-4 no-wrap"):
        ui.label(node.title).classes("nb-title break-words min-w-0")
        ui.label(node.status.value).classes("nb-stamp mt-2 mr-2").style(
            f"color:{STATUS_INK[node.status]}"
        )
    with ui.row().classes("gap-x-6 gap-y-0"):
        ui.label(f"Created: {node.created_at:{_TIME_FORMAT}}").classes("nb-meta")
        if node.executed_at is not None:
            ui.label(f"Finished: {node.executed_at:{_TIME_FORMAT}}").classes("nb-meta")
    if node.abandon_reason is not None:
        ui.label(f"Abandon reason: {node.abandon_reason}").classes(
            "nb-hand break-words max-w-full"
        ).style(f"color:{STATUS_INK[NodeStatus.ABANDONED]}")
    _render_actions(node.node_id)
    with ui.element("div").classes("nb-columns"):
        _render_parameters(node)
        _render_results(node)
    _render_notes(node)
    _render_attachments(node)
    _render_parents(node, titles)


def _render_actions(node_id: str) -> None:
    with ui.row().classes("gap-2 flex-wrap"):
        ui.button("Branch experiment", icon="call_split", on_click=lambda: _open_branch_dialog(node_id))
        ui.button("Start", icon="play_arrow", on_click=lambda: _do_start(node_id))
        ui.button("Complete", icon="check", on_click=lambda: _do_complete(node_id))
        ui.button("Abandon", icon="block", on_click=lambda: _open_abandon_dialog(node_id))
        ui.button(
            "Edit details", icon="edit", on_click=lambda: _open_details_dialog(node_id)
        ).props("outline")
        ui.button(
            "Delete", icon="delete", on_click=lambda: _open_delete_dialog(node_id)
        ).props("color=negative outline")


def _render_heading(heading: str, is_empty: bool, empty_text: str) -> None:
    ui.label(heading).classes("nb-heading")
    if is_empty:
        ui.label(empty_text).classes("nb-none")


def _render_parameters(node: ExperimentNode) -> None:
    with ui.column().classes("w-full gap-1"):
        _render_heading("Parameters", not node.parameters, "No parameters.")
        for name, value in node.parameters.items():
            text = "(empty)" if value is None else _value_to_str(value)
            ui.label(f"{name}: {text}").classes("nb-value break-all")
        ui.button(
            "Edit parameters", on_click=lambda: _open_parameters_dialog(node.node_id)
        ).props("size=sm outline")


def _render_results(node: ExperimentNode) -> None:
    node_id = node.node_id
    with ui.column().classes("w-full gap-1"):
        _render_heading("Results", not node.results, "No results yet.")
        for name, value in node.results.items():
            text = _value_to_str(value)
            with ui.row().classes("w-full items-center gap-1 no-wrap"):
                ui.label(f"{name}: {text}").classes("nb-value break-all min-w-0 grow")
                ui.button(
                    "Correct", on_click=lambda n=name, t=text: _open_correct_dialog(node_id, n, t)
                ).props("size=sm flat dense")
                ui.button("Remove", on_click=lambda n=name: _do_remove_result(node_id, n)).props(
                    "size=sm flat dense"
                )
        ui.button("Add result", on_click=lambda: _open_result_dialog(node_id)).props(
            "size=sm outline"
        )


def _render_attachments(node: ExperimentNode) -> None:
    with ui.column().classes("w-full gap-1 items-start"):
        _render_heading("Attachments", not node.attachments, "No attachments.")
        for attachment in node.attachments:
            if service.is_image(attachment):
                ui.button(
                    attachment.label, icon="image", on_click=lambda a=attachment: _open_image(a)
                ).props("flat align=left").classes("nb-tape break-all")
            elif service.is_web_link(attachment):
                ui.link(attachment.label, attachment.target, new_tab=True).classes(
                    "text-sm break-all"
                )
            else:
                ui.label(f"{attachment.label}: {attachment.target}").classes("text-sm break-all")


def _render_notes(node: ExperimentNode) -> None:
    with ui.column().classes("w-full gap-1"):
        _render_heading("Notes", not node.notes, "No notes.")
        if node.notes:
            ui.label(node.notes).classes("nb-hand whitespace-pre-wrap break-words max-w-full")


def _render_parents(node: ExperimentNode, titles: dict[str, str]) -> None:
    node_id = node.node_id
    with ui.column().classes("w-full gap-1"):
        _render_heading("Parents", not node.parent_ids, "No parents.")
        for parent_id in node.parent_ids:
            title = titles[parent_id]
            if parent_id == node.primary_parent_id:
                ui.label(f"Primary: {title}").classes("text-sm break-all")
            else:
                with ui.row().classes("w-full items-center gap-2 no-wrap"):
                    ui.label(f"Extra: {title}").classes("text-sm break-all min-w-0")
                    ui.button(
                        "Unlink",
                        on_click=lambda p=parent_id, t=title: _open_unlink_dialog(node_id, p, t),
                    ).props("size=sm outline")
        with ui.row().classes("items-center gap-2"):
            choice = ui.select(options=titles, label="Extra parent").classes("w-64")
            ui.button("Link parent", on_click=lambda: _do_link(node_id, choice.value)).props(
                "size=sm outline"
            )


# -------------------------------------------------------------------- dialogs


def _new_dialog(heading: str, persistent: bool = True) -> tuple[ui.dialog, ui.card]:
    """Create a dialog outside the detail. It is deleted after it closes."""
    with _page().root:
        dialog = ui.dialog()
    if persistent:
        dialog.props("persistent")
    dialog.on("hide", dialog.delete)
    with dialog:
        card = ui.card().classes("w-[40rem] max-w-full")
    with card:
        ui.label(heading).classes("nb-dialog-title break-words max-w-full")
    return dialog, card


def _dialog_buttons(
    dialog: ui.dialog, text: str, on_click: Callable[[], None], props: str = ""
) -> None:
    with ui.row().classes("w-full gap-2 justify-end"):
        ui.button("Cancel", on_click=dialog.close).props("outline")
        ui.button(text, on_click=on_click).props(props)


def _row_editor(
    first_label: str, second_label: str, items: list[tuple[str, str]], add_text: str
) -> Callable[[], list[tuple[str, str]]]:
    """Show rows with two text fields. Return a function that reads the typed rows."""
    container = ui.column().classes("w-full gap-1")
    rows: list[tuple[ui.input, ui.input]] = []

    def add(first: str = "", second: str = "") -> None:
        with container, ui.row().classes("w-full items-center gap-2 no-wrap") as row:
            entry = (
                ui.input(first_label, value=first).classes("w-40"),
                ui.input(second_label, value=second).classes("grow"),
            )
            ui.button(icon="delete", on_click=lambda: remove(row, entry)).props(
                'flat dense aria-label="Remove row"'
            )
        rows.append(entry)

    def remove(row: ui.row, entry: tuple[ui.input, ui.input]) -> None:
        rows.remove(entry)
        row.delete()

    def collect() -> list[tuple[str, str]]:
        typed = [(first.value or "", second.value or "") for first, second in rows]
        return [(first, second) for first, second in typed if first.strip() or second.strip()]

    for first, second in items:
        add(first, second)
    ui.button(add_text, on_click=lambda: add()).props("outline size=sm")
    return collect


def _parameter_editor(
    parameters: dict[str, Value | None],
) -> Callable[[], list[tuple[str, str]]]:
    ui.label("Parameters").classes("text-sm font-medium")
    items = [(name, _value_to_str(value)) for name, value in parameters.items()]
    return _row_editor("Name", "Value", items, "Add parameter")


# ----------------------------------------------------- UC-01 and UC-02 actions


def _open_baseline_dialog() -> None:
    """UC-01: Show an empty form for the baseline."""
    dialog, card = _new_dialog("New baseline")
    with card:
        title = ui.input("Title").classes("w-full")
        notes = ui.textarea("Notes").classes("w-full")
        collect = _parameter_editor({})
        _dialog_buttons(
            dialog,
            "Create",
            lambda: _do_create_baseline(title.value or "", collect(), notes.value or "", dialog),
        )
    dialog.open()


def _do_create_baseline(
    title: str, parameters: list[tuple[str, str]], notes: str, dialog: ui.dialog
) -> None:
    """UC-01: Create the baseline experiment and show it on the graph."""
    node = _attempt(lambda: service.create_baseline(title, parameters, notes))
    if node is not None:
        dialog.close()
        _show_on_graph(node.node_id)


def _open_branch_dialog(parent_id: str) -> None:
    """UC-02: Show a form filled with the parent's parameters."""
    parent = _attempt(lambda: service.get_node(parent_id))
    if parent is None:
        return
    dialog, card = _new_dialog(f"Branch from '{parent.title}'")
    with card:
        title = ui.input("Title").classes("w-full")
        collect = _parameter_editor(parent.parameters)
        _dialog_buttons(
            dialog, "Create", lambda: _do_branch(parent_id, title.value or "", collect(), dialog)
        )
    dialog.open()


def _do_branch(
    parent_id: str, title: str, parameters: list[tuple[str, str]], dialog: ui.dialog
) -> None:
    """UC-02: Create the branch and show its new arrow on the graph."""
    child = _attempt(lambda: service.branch(parent_id, title, parameters))
    if child is not None:
        dialog.close()
        _show_on_graph(child.node_id)


# --------------------------------------------------------------- UC-03 actions


def _save(action: Callable[[], Any], dialog: ui.dialog | None = None) -> None:
    """Run a change. Close its dialog and redraw the page only if it worked."""
    if _attempt(action) is None:
        return
    if dialog is not None:
        dialog.close()
    _refresh()


def _open_parameters_dialog(node_id: str) -> None:
    """UC-03: Show a form to edit the parameters."""
    node = _attempt(lambda: service.get_node(node_id))
    if node is None:
        return
    dialog, card = _new_dialog("Edit parameters")
    with card:
        collect = _parameter_editor(node.parameters)
        _dialog_buttons(
            dialog,
            "Save",
            lambda: _save(lambda: service.update_parameters(node_id, collect()), dialog),
        )
    dialog.open()


def _do_start(node_id: str) -> None:
    """UC-03: Start the experiment."""
    _save(lambda: service.start(node_id))


def _open_result_dialog(node_id: str) -> None:
    """UC-03: Show a form to add a result."""
    dialog, card = _new_dialog("Add result")
    with card:
        name = ui.input("Result name").classes("w-full")
        value = ui.input("Result value").classes("w-full")
        _dialog_buttons(
            dialog,
            "Save",
            lambda: _save(
                lambda: service.add_result(node_id, name.value or "", value.value or ""), dialog
            ),
        )
    dialog.open()


def _open_correct_dialog(node_id: str, name: str, current: str) -> None:
    """UC-03: Show a form to correct a result."""
    dialog, card = _new_dialog(f"Correct result '{name}'")
    with card:
        value = ui.input("New value", value=current).classes("w-full")
        _dialog_buttons(
            dialog,
            "Save",
            lambda: _save(lambda: service.correct_result(node_id, name, value.value or ""), dialog),
        )
    dialog.open()


def _do_remove_result(node_id: str, name: str) -> None:
    """UC-03: Remove a result."""
    _save(lambda: service.remove_result(node_id, name))


def _do_complete(node_id: str) -> None:
    """UC-03: Complete the experiment."""
    _save(lambda: service.complete(node_id))


def _open_abandon_dialog(node_id: str) -> None:
    """UC-03: Ask for the reason, then abandon the experiment."""
    dialog, card = _new_dialog("Abandon experiment")
    with card:
        reason = ui.input("Reason").classes("w-full")
        _dialog_buttons(
            dialog,
            "Abandon",
            lambda: _save(lambda: service.abandon(node_id, reason.value or ""), dialog),
            "color=negative",
        )
    dialog.open()


def _open_details_dialog(node_id: str) -> None:
    """UC-03: Show a form to edit the title, notes and attachments."""
    node = _attempt(lambda: service.get_node(node_id))
    if node is None:
        return
    dialog, card = _new_dialog("Edit details")
    with card:
        title = ui.input("Title", value=node.title).classes("w-full")
        notes = ui.textarea("Notes", value=node.notes).classes("w-full")
        ui.label("Attachments").classes("text-sm font-medium")
        collect = _row_editor(
            "Label",
            "File path or web link",
            [(attachment.label, attachment.target) for attachment in node.attachments],
            "Add attachment",
        )
        _dialog_buttons(
            dialog,
            "Save",
            lambda: _save(
                lambda: service.edit_details(
                    node_id,
                    title.value or "",
                    notes.value or "",
                    [Attachment(label.strip(), _clean_target(target)) for label, target in collect()],
                ),
                dialog,
            ),
        )
    dialog.open()


# --------------------------------------------------------------- UC-04 actions


def _open_image(attachment: Attachment) -> None:
    """UC-04: Show an image attachment in a popup."""
    source = _attempt(lambda: service.get_image(attachment))
    if source is None:
        return
    dialog, card = _new_dialog(attachment.label, persistent=False)
    with card:
        ui.image(source).props("fit=contain").classes("w-full max-h-[70vh]")
        ui.button("Close", on_click=dialog.close).classes("self-end")
    dialog.open()


# --------------------------------------------------------------- UC-05 actions


def _on_search_change() -> None:
    """UC-05: Search again after the keyword or the statuses changed."""
    _refresh(detail=False)


def _do_add_condition() -> None:
    """UC-05: Add a search condition."""
    page = _page()
    new_filter = _attempt(
        lambda: service.add_condition(
            _current_filter(),
            page.condition_name.value or "",
            page.condition_operator.value,
            page.condition_value.value or "",
        )
    )
    if new_filter is None:
        return
    page.condition_name.value = ""
    page.condition_value.value = ""
    _set_conditions(list(new_filter.conditions))


def _do_remove_condition(index: int) -> None:
    """UC-05: Remove a search condition."""
    conditions = _page().conditions
    _set_conditions(conditions[:index] + conditions[index + 1:])


def _set_conditions(conditions: list[SearchCondition]) -> None:
    page = _page()
    page.conditions = conditions
    with page.root:
        page.conditions_row.clear()
        with page.conditions_row:
            for index, condition in enumerate(conditions):
                with ui.row().classes("items-center gap-1 nb-chip"):
                    ui.label(
                        f"{condition.name} {condition.operator} {_value_to_str(condition.value)}"
                    ).classes("nb-value break-all")
                    ui.button(
                        icon="close", on_click=lambda i=index: _do_remove_condition(i)
                    ).props('flat dense size=xs aria-label="Remove condition"')
        _refresh(detail=False)


def _replace_filter(statuses: list[str]) -> None:
    page = _page()
    page.refreshing = True  # search once at the end, not once for every field
    page.keyword.value = ""
    page.statuses.value = statuses
    page.condition_name.value = ""
    page.condition_value.value = ""
    page.refreshing = False
    _set_conditions([])


def _do_todo() -> None:
    """UC-05: Remove the other filters and show the planned experiments."""
    _replace_filter([NodeStatus.PLANNED.value])


def _do_clear() -> None:
    """UC-05: Remove all filters."""
    _replace_filter([])


# --------------------------------------------------------------- UC-06 actions


def _do_link(child_id: str, parent_id: str | None) -> None:
    """UC-06: Link an extra parent."""
    if parent_id is None:
        _notify("Choose an extra parent first.", "warning")
        return
    _save(lambda: service.link_parent(child_id, parent_id))


def _open_unlink_dialog(child_id: str, parent_id: str, parent_title: str) -> None:
    """UC-06: Ask to confirm, then unlink the extra parent."""
    dialog, card = _new_dialog("Unlink extra parent?")
    with card:
        ui.label(f"The dashed arrow from '{parent_title}' will be removed.").classes("break-all")
        _dialog_buttons(
            dialog,
            "Unlink",
            lambda: _save(lambda: service.unlink_parent(child_id, parent_id), dialog),
            "color=negative",
        )
    dialog.open()


def _open_delete_dialog(node_id: str) -> None:
    """UC-06: Show what a delete changes and ask to confirm."""
    preview = _attempt(lambda: service.preview_delete(node_id))
    if preview is None:
        return
    titles = {node.node_id: node.title for node in service.get_nodes()}
    dialog, card = _new_dialog("Delete experiment?")
    with card:
        ui.label(f"'{titles[node_id]}' will be deleted.").classes("break-all")
        if preview.moved_child_ids:
            ui.label(f"These children move to '{titles[preview.new_parent_id]}':").classes(
                "font-medium break-words max-w-full"
            )
            for child_id in preview.moved_child_ids:
                ui.label(f"- {titles[child_id]}").classes("text-sm break-all")
        if preview.unlinked_child_ids:
            ui.label("These children lose the dashed link and keep their primary parent:").classes(
                "font-medium"
            )
            for child_id in preview.unlinked_child_ids:
                ui.label(f"- {titles[child_id]}").classes("text-sm break-all")
        _dialog_buttons(dialog, "Delete", lambda: _do_delete(node_id, dialog), "color=negative")
    dialog.open()


def _do_delete(node_id: str, dialog: ui.dialog) -> None:
    """UC-06: Delete the experiment after the researcher confirmed."""
    global closed_error
    try:
        service.delete(node_id)
    except _DOMAIN_ERRORS as error:
        _notify_error(error)
        if isinstance(error, StorageError) and _notebook_closed():
            closed_error = error
            _show_closed()
        return
    dialog.close()
    _select(None)


# ----------------------------------------------------------------------- page


def _build_search_bar(page: SimpleNamespace) -> None:
    with ui.row().classes("w-full items-center gap-2 flex-wrap"):
        page.keyword = ui.input(
            "Keyword", placeholder="Search...", on_change=_on_search_change
        ).classes("w-48")
        page.statuses = ui.select(
            options=[status.value for status in NodeStatus],
            multiple=True,
            value=[],
            label="Status",
            on_change=_on_search_change,
        ).classes("w-48")
        page.condition_name = ui.input("Condition name", placeholder="accuracy").classes("w-36")
        page.condition_operator = ui.select(
            options=["=", "<", "<=", ">", ">="], value="=", label="Operator"
        ).classes("w-24")
        page.condition_value = ui.input("Condition value", placeholder="0.9").classes("w-36")
        ui.button("Add condition", on_click=_do_add_condition)
        ui.button("To do", on_click=_do_todo)
        ui.button("Clear", on_click=_do_clear).props("outline")
    page.conditions_row = ui.row().classes("w-full items-center gap-2 flex-wrap")
    with ui.row().classes("w-full items-baseline gap-3 no-wrap"):
        page.matches_label = ui.label().classes("nb-meta whitespace-nowrap")
        page.matches = ui.row().classes("grow min-w-0 gap-x-3 gap-y-0 nb-index")


def _build_toolbar(page: SimpleNamespace) -> None:
    """UC-04: Show the legend, the zoom buttons and the dropdown."""
    with ui.row().classes("w-full items-center justify-between gap-x-6 gap-y-0"):
        _render_legend()
        with ui.row().classes("items-center gap-x-1 gap-y-0"):
            ui.button(icon="remove").props('flat dense aria-label="Zoom out"').on(
                "click", js_handler="() => window.nbView?.zoom(1 / 1.25)"
            )
            ui.label("100%").classes("nb-zoom-level")
            ui.button(icon="add").props('flat dense aria-label="Zoom in"').on(
                "click", js_handler="() => window.nbView?.zoom(1.25)"
            )
            ui.button("Fit").props("outline size=sm").classes("mr-6").on(
                "click", js_handler="() => window.nbView?.fit()"
            )
            page.dropdown = ui.select(
                options={}, label="Open experiment", on_change=_on_dropdown_change
            ).classes("w-64")


def _build_page() -> None:
    page = SimpleNamespace(selected_id=None, conditions=[], refreshing=False, message=None)
    app.storage.client["page"] = page

    with ui.header().classes("items-center justify-between nb-header"):
        ui.label("Experimenters' Notebook").classes("nb-cover")
        page.new_button = ui.button(
            "New baseline", icon="add", color=None, on_click=_open_baseline_dialog
        ).classes("nb-new")

    page.root = ui.column().classes("w-full gap-6 p-2")
    with page.root:
        with ui.column().classes("w-full gap-2 nb-sheet nb-card"):
            _build_search_bar(page)
        with ui.column().classes("w-full gap-2 nb-sheet nb-grid"):
            _build_toolbar(page)
            page.empty = ui.column().classes("w-full items-center gap-0 nb-empty")
            with page.empty:
                ui.label("No experiments yet")
                ui.label("Click New baseline to write the first page.").classes("nb-none")
            page.viewport = ui.element("div").classes("nb-viewport")
            with page.viewport:
                page.graph = ui.mermaid(
                    "graph TD", config=_GRAPH_CONFIG, on_node_click=_on_node_click
                ).classes("nb-graph")
        page.detail_dialog = ui.dialog().on_value_change(_on_detail_change)
        with page.detail_dialog, ui.column().classes("gap-0 nb-sheet nb-page"):
            ui.button("Close", icon="close", on_click=page.detail_dialog.close).props(
                "flat dense size=sm"
            ).classes("self-end nb-close")
            page.detail = ui.column().classes("w-full gap-4")
        ui.run_javascript(_PAN_ZOOM_JS)
    _refresh()


def _index() -> None:
    """UC-04: Show the notebook, or the reason why it isn't open."""
    ui.add_css(_STYLE + _graph_style())
    ui.colors(primary=_INK, negative=STATUS_INK[NodeStatus.ABANDONED])
    if open_error is not None:
        _render_problem("Could not open the notebook", str(open_error), open_error.paths)
    elif _notebook_closed():
        _render_closed()
    else:
        _build_page()


def _startup() -> None:
    """UC-04: Open the notebook folder once, when the app starts."""
    global service, open_error
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else "notebook")
    service = NotebookService(NodeStorageRepository(folder))
    try:
        service.open_notebook()
    except StorageError as error:
        open_error = error


if __name__ == "__main__":
    _startup()
    # A host like Railway sets PORT and needs the app reachable from outside.
    # Run locally, the app stays on 127.0.0.1:8080 as before.
    hosted = "PORT" in os.environ
    ui.run(
        _index,
        host=os.environ.get("HOST", "0.0.0.0" if hosted else "127.0.0.1"),
        port=int(os.environ.get("PORT", "8080")),
        title="Experimenters' Notebook",
        reload=False,
    )
