import bisect
import time
from enum import Enum, auto

from PySide6.QtCore import QPoint, QPointF, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAbstractTextDocumentLayout,
    QBrush,
    QColor,
    QPainter,
    QPalette,
    QTextCharFormat,
    QTextCursor,
    QTextTable,
)
from PySide6.QtWidgets import QTextBrowser, QTextEdit


class PageOrientation(Enum):
    Portrait = auto()
    Landscape = auto()


class PaginatedTextBrowser(QTextBrowser):
    heightChanged = Signal(int)
    pageCountChanged = Signal(int)
    layoutLimitReached = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.is_paginated = True
        self.is_draft_mode = False
        self.needs_mask_rebuild = True
        self._page_breaks = [0.0, 0.0]
        self._table_hits = []
        self._sel_anchor = None
        # Qt engine wall: total layout height cannot exceed ~2^23 px
        self._layout_height_limit = 8_388_608.0
        self._layout_limit_hit = False
        self._virtual_y = 0.0
        self._total_document_height = 1.0
        self._last_total_height = -1.0
        self._host_top_margin = 0.0
        self.window_pages = 8
        # y -> block map for our own hit-testing (paragraph path):
        # Qt's cursorForPosition is unreliable in our painted space.
        self._block_tops = []
        self._block_positions = []
        # Earliest edit position since the last scan (region rescan input)
        self._last_edit_from = None
        self._scan_block_count = 0
        self._char_delta = 0
        # True when content or page geometry changed since the last scan
        self._scan_dirty = True
        # Live state of a chunked (resumable) page-break scan
        self._scan_state = None
        self._scan_hits_backup = None

        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameStyle(self.Shape.NoFrame)

        dpi = self.logicalDpiX()
        self.mm_to_px = dpi / 25.4

        self.base_width_mm = 210
        self.base_height_mm = 297
        self.margin = 25 * self.mm_to_px
        self.page_spacing = 15

        self.orientation = PageOrientation.Portrait

        self.desk_color = QColor("#0f172a")
        self.page_color = QColor("#FFFFFF")

        self.update_page_size()

        self.document().setDocumentMargin(0)
        self.document().setPageSize(QSizeF(self.content_width, self.content_height))
        self.document().setTextWidth(self.content_width)

        self.last_page_count = -1
        self.last_total_height = -1

        self.layout_timer = QTimer(self)
        self.layout_timer.setSingleShot(True)
        self.layout_timer.setInterval(100)
        self.layout_timer.timeout.connect(self.update_layout)
        self.document().contentsChanged.connect(self._schedule_layout)
        self.document().contentsChange.connect(self._on_contents_change)

        self.selectionChanged.connect(self.viewport().update)
        self.verticalScrollBar().valueChanged.connect(self._pin_internal_scroll)

        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self.blink_cursor)
        self.cursor_timer.start(400)
        self.cursor_visible = True

        self.draft_timer = QTimer(self)
        self.draft_timer.setSingleShot(True)
        self.draft_timer.setInterval(300)
        self.draft_timer.timeout.connect(self.exit_draft_mode)

        self._scan_chunk_timer = QTimer(self)
        self._scan_chunk_timer.setSingleShot(True)
        self._scan_chunk_timer.setInterval(8)
        self._scan_chunk_timer.timeout.connect(self._scan_step)

        self.update_layout()
        self.update_style()

    def update_page_size(self):
        if self.orientation == PageOrientation.Portrait:
            self.page_width = self.base_width_mm * self.mm_to_px
            self.page_height = self.base_height_mm * self.mm_to_px
        else:
            self.page_width = self.base_height_mm * self.mm_to_px
            self.page_height = self.base_width_mm * self.mm_to_px

        self.content_width = self.page_width - (2 * self.margin)
        self.content_height = self.page_height - (2 * self.margin)
        self.setFixedWidth(int(self.page_width))
        self.setLineWrapMode(QTextEdit.LineWrapMode.FixedPixelWidth)
        self.setLineWrapColumnOrWidth(int(self.content_width))
        self._virtual_window_height = self.window_pages * (
            self.page_height + self.page_spacing
        )

    def setOrientation(self, orientation):
        if self.orientation != orientation:
            self.orientation = orientation
            self.update_page_size()

            if self.is_paginated:
                self.setPaginated(False)
                self.setPaginated(True)
            else:
                self.document().setPageSize(QSizeF(self.content_width, 9999999))
                self.document().setTextWidth(self.content_width)
                self.layout_timer.start()
                self.update()

    def blink_cursor(self):
        self.cursor_visible = not self.cursor_visible
        if self.hasFocus() and not self.isReadOnly():
            self.viewport().update()

    def setDeskColor(self, color):
        self.desk_color = QColor(color)
        self.update_style()
        self.viewport().update()

    def setPageColor(self, color):
        self.page_color = QColor(color)
        self.viewport().update()

    def update_style(self):
        if self.is_paginated:
            self.setStyleSheet(
                f"QTextBrowser {{ background-color: {self.desk_color.name()}; color: #000000; border: none; padding: 0px; margin: 0px; }}"
            )
        else:
            self.setStyleSheet(
                f"QTextBrowser {{ background-color: {self.page_color.name()}; color: #000000; border: none; }}"
            )

    def setPaginated(self, enabled):
        if self.is_paginated != enabled:
            self.is_paginated = enabled

            if not enabled:
                self.clearMask()
                self.document().setPageSize(QSizeF(self.content_width, 9999999))
            else:
                self.document().setPageSize(
                    QSizeF(self.content_width, self.content_height)
                )
                self.needs_mask_rebuild = True

            self._scan_dirty = True  # page geometry changed: rescan
            self.layout_timer.start()
            self.update_style()
            self.update()

    def _schedule_layout(self):
        if self.is_draft_mode:
            # While typing on a large document, no background rescans:
            if self.document().blockCount() > 20000:
                return
            interval = 300
        else:
            interval = 100
        self.layout_timer.setInterval(interval)
        if not self.layout_timer.isActive():
            self.layout_timer.start()

    def _check_layout_limit(self):
        """Qt's text engine cannot lay out beyond ~2^23 px total height.

        INPUT line (0.93): past it, new typing/pastes are rejected and
        deleting ANY amount re-enables editing immediately (no hysteresis
        band - the input ceiling itself keeps the document below the
        danger zone).
        """
        doc_height = self._page_breaks[-1] if len(self._page_breaks) >= 2 else 0.0
        if self._layout_limit_hit:
            if doc_height < self._layout_height_limit * 0.93:
                self._layout_limit_hit = False
                return False
            return True
        if doc_height >= self._layout_height_limit * 0.93:
            self._layout_limit_hit = True
            self.layoutLimitReached.emit()
            return True
        return False

    def _scan_is_dangerous(self):
        """SCAN line (0.98): the page-break scan stops only in the real
        danger zone. Uses the last computed break - document().size()
        would force Qt to re-flow everything below the latest edit."""
        if len(self._page_breaks) < 2:
            return False
        if self._page_breaks[-1] < self._layout_height_limit * 0.98:
            return False
        # Near the wall only: confirm with the live layout (rare path).
        return self.document().size().height() >= self._layout_height_limit * 0.98

    def _on_contents_change(self, position, removed, added):
        """Tracks the earliest edit position for region rescans."""
        if self._last_edit_from is None or position < self._last_edit_from:
            self._last_edit_from = position
        self._scan_dirty = True
        self._char_delta += added - removed
        if self._scan_state is not None:
            # New edits invalidate the running chunked scan state; restore
            # the pre-scan hit list (the partial one is inconsistent).
            self._scan_state = None
            self._scan_chunk_timer.stop()
            if self._scan_hits_backup is not None:
                self._table_hits = self._scan_hits_backup
                self._scan_hits_backup = None

    def _region_rescan_possible(self):
        """Fast path: rescan only from the page containing the earliest
edit. Returns (page_index, start_block_index, page_start_y) or
None for a full scan."""
        breaks = self._page_breaks
        tops = self._block_tops
        positions = self._block_positions
        if self._scan_is_dangerous() or len(breaks) < 2 or not tops:
            return None
        edit_from = self._last_edit_from
        if edit_from is None:
            return None

        # block containing (or just before) the earliest edit
        idx_e = bisect.bisect_right(positions, edit_from) - 1
        idx_e = max(0, min(idx_e, len(tops) - 1))
        y_e = tops[idx_e]

        # page containing that block, clamped to the last real page
        page = bisect.bisect_right(breaks, y_e) - 1
        page = max(0, min(page, len(breaks) - 2))
        region_start_y = breaks[page]

        start_idx = bisect.bisect_right(tops, region_start_y) - 1
        if start_idx < 0 or start_idx >= len(tops):
            return None
        if tops[start_idx] != region_start_y:
            return None  # page starts mid-block or at a table boundary
        first_pos = positions[start_idx]

        for frame in self.document().rootFrame().childFrames():
            if (
                isinstance(frame, QTextTable)
                and frame.firstPosition() <= first_pos <= frame.lastPosition()
            ):
                return None  # region would start inside a table
        return page, start_idx, region_start_y

    def _heal_patch_info(self, heal_info, block, top):
        """Heal point detection for region rescans."""
        old_positions = heal_info["positions"]
        old_tops = heal_info["tops"]
        old_breaks = heal_info["breaks"]
        chars = heal_info["chars"]
        if not old_positions:
            return None
        old_pos = block.position() - chars
        idx = bisect.bisect_right(old_positions, old_pos) - 1
        if idx < 0 or old_positions[idx] != old_pos:
            return None
        y_old = old_tops[idx]
        j = bisect.bisect_right(old_breaks, y_old) - 1
        if j < 1 or old_breaks[j] != y_old:
            return None
        return top - y_old, j, idx

    def _scan_step(self):
        """Drives a chunked page-break scan (idle timer, ~10 ms slices)."""
        state = self._scan_state
        if state is None:
            self._scan_chunk_timer.stop()
            return
        if state["last_bottom"] >= self._layout_height_limit * 0.98:
            # Walked into the danger zone: stop, keep partial results.
            self._scan_state = None
            self._scan_chunk_timer.stop()
            return
        self._compute_page_breaks(deadline=time.perf_counter() + 0.005)
        if self._scan_state is not None and not self._scan_chunk_timer.isActive():
            self._scan_chunk_timer.start()

    def _apply_paginated_bookkeeping(self):
        """Recomputes widget height, signals and scroll from the current
        page breaks (full OR partial: chunked scans commit progress)."""
        num_pages = max(1, len(self._page_breaks) - 1)
        total_height = (num_pages * self.page_height) + (
            (num_pages - 1) * self.page_spacing
        )
        self._total_document_height = total_height
        new_height = int(min(total_height, self._virtual_window_height))

        height_changed = self.height() != new_height
        if height_changed:
            self.setFixedHeight(new_height)
        total_changed = total_height != self._last_total_height
        if height_changed or total_changed:
            self.heightChanged.emit(new_height)
        self._last_total_height = total_height

        if num_pages != self.last_page_count or new_height != self.last_total_height:
            self.last_page_count = num_pages
            self.last_total_height = new_height
            self.pageCountChanged.emit(num_pages)
            self.needs_mask_rebuild = True

        if not self.is_draft_mode and self.needs_mask_rebuild:
            self.clearMask()
            self.needs_mask_rebuild = False
        self._sync_internal_scrollbar()

    def _scan_init_state(self):
        """Builds the fresh page-break scan state (full or region rescan).

        Returns the same dict shape the chunked scan saves on budget
        exhaustion, so resume and init share one code path. Instance data
        (breaks/map/hits) is only published at scan completion - consumers
        always see a consistent, complete snapshot.
        """
        doc = self.document()
        tables = []
        for frame in doc.rootFrame().childFrames():
            if isinstance(frame, QTextTable):
                fmt = frame.format()
                pad = float(fmt.border() + fmt.cellSpacing())
                tables.append((frame.firstPosition(), frame.lastPosition(), pad, frame))
        tables.sort(key=lambda t: t[0])

        region = self._region_rescan_possible()
        if region is not None:
            # Region rescan: pages above the earliest edit are already
            # correct (their content is unchanged) - scan from that page.
            region_page, start_idx, region_start_y = region
            first_pos = self._block_positions[start_idx]
            block = doc.findBlock(first_pos)
            if block.isValid():
                old_breaks = self._page_breaks
                old_tops = self._block_tops
                old_positions = self._block_positions
                old_hits = list(self._table_hits)
                breaks = list(old_breaks[: region_page + 1])
                block_tops = list(old_tops[:start_idx])
                block_positions = list(old_positions[:start_idx])
                last_bottom = region_start_y
                kept_hits = []
                for h in old_hits:
                    try:
                        if h[2].lastPosition() < first_pos:
                            kept_hits.append(h)
                    except RuntimeError:
                        pass  # table was deleted since the last scan
                self._scan_hits_backup = self._table_hits
                self._table_hits = kept_hits
                heal_info = {
                    "breaks": old_breaks,
                    "tops": old_tops,
                    "positions": old_positions,
                    "hits": old_hits,
                    "chars": self._char_delta,
                }
                return {
                    "block_pos": block.position(),
                    "breaks": breaks,
                    "tops": block_tops,
                    "positions": block_positions,
                    "last_bottom": last_bottom,
                    "current_table": None,
                    "table_top": 0.0,
                    "table_bottom": 0.0,
                    "table_pad": 0.0,
                    "row_extents": {},
                    "table_index": 0,
                    "tables": tables,
                    "heal_info": heal_info,
                }
        # Full scan (also the fallback when the region start drifted).
        self._scan_hits_backup = self._table_hits
        self._table_hits = []
        return {
            "block_pos": 0,
            "breaks": [0.0],
            "tops": [],
            "positions": [],
            "last_bottom": 0.0,
            "current_table": None,
            "table_top": 0.0,
            "table_bottom": 0.0,
            "table_pad": 0.0,
            "row_extents": {},
            "table_index": 0,
            "tables": tables,
            "heal_info": None,
        }

    def _compute_page_breaks(self, deadline=None):
        """Compute table-aware page breaks and publish them atomically.

Large scans run in ~10 ms idle slices; small documents finish synchronously."""
        if self._scan_is_dangerous():
            return  # danger zone only: keep the last computed breaks

        state = self._scan_state
        if state is None and not self._scan_dirty:
            return  # content unchanged since the last scan
        # A pending state resumes below; _on_contents_change invalidates
        # it (and restores the hit list) when new edits arrive.

        doc = self.document()
        layout = doc.documentLayout()
        content_h = self.content_height

        if state is None:
            state = self._scan_init_state()
        breaks = state["breaks"]
        block_tops = state["tops"]
        block_positions = state["positions"]
        last_bottom = state["last_bottom"]
        current_table = state["current_table"]
        table_top = state["table_top"]
        table_bottom = state["table_bottom"]
        table_pad = state["table_pad"]
        row_extents = state["row_extents"]
        table_index = state["table_index"]
        tables = state["tables"]
        table_count = len(tables)
        heal_info = state["heal_info"]
        block = doc.findBlock(state["block_pos"])

        if deadline is None:
            if doc.blockCount() <= 600:
                deadline = time.perf_counter() + 10.0
            else:
                deadline = time.perf_counter() + 0.005

        while block.isValid():
            if time.perf_counter() >= deadline:
                # Budget exhausted: save the resumable state, commit the
                self._scan_state = {
                    "block_pos": block.position(),
                    "breaks": breaks,
                    "tops": block_tops,
                    "positions": block_positions,
                    "last_bottom": last_bottom,
                    "current_table": current_table,
                    "table_top": table_top,
                    "table_bottom": table_bottom,
                    "table_pad": table_pad,
                    "row_extents": row_extents,
                    "table_index": table_index,
                    "tables": tables,
                    "heal_info": heal_info,
                }
                self._scan_chunk_timer.start()
                return
            rect = layout.blockBoundingRect(block)
            top = rect.y()
            bottom = top + rect.height()
            last_bottom = max(last_bottom, bottom)
            block_tops.append(top)
            block_positions.append(block.position())

            # Merge-join membership: blocks and tables both advance in
            pos = block.position()
            while table_index < table_count and tables[table_index][1] < pos:
                table_index += 1
            hit_frame = None
            hit_pad = 0.0
            if table_index < table_count:
                tp0, tp1, pad, frame = tables[table_index]
                if tp0 <= pos <= tp1:
                    hit_frame = frame
                    hit_pad = pad

            if hit_frame is not None:
                if hit_frame is not current_table:
                    if current_table is not None:
                        self._flush_table(
                            breaks,
                            current_table,
                            table_top,
                            table_bottom,
                            table_pad,
                            row_extents,
                        )
                    current_table = hit_frame
                    table_top = top - hit_pad
                    table_bottom = bottom + hit_pad
                    table_pad = hit_pad
                    row_extents = {}
                else:
                    table_bottom = max(table_bottom, bottom + hit_pad)
                cell = hit_frame.cellAt(block.position())
                if cell.isValid():
                    row = cell.row()
                    ext = row_extents.get(row)
                    if ext is None:
                        row_extents[row] = [top, bottom]
                    else:
                        ext[0] = min(ext[0], top)
                        ext[1] = max(ext[1], bottom)
            else:
                if current_table is not None:
                    self._flush_table(
                        breaks,
                        current_table,
                        table_top,
                        table_bottom,
                        table_pad,
                        row_extents,
                    )
                    current_table = None
                if bottom - breaks[-1] > content_h + 0.01:
                    if top > breaks[-1] + 0.01 and (bottom - top) <= content_h + 0.01:
                        breaks.append(top)
                    else:
                        self._split_long_block(
                            block, top, bottom, breaks, content_h
                        )
                    if heal_info is not None:
                        patch = self._heal_patch_info(heal_info, block, top)
                        if patch is not None:
                            delta, j_old, idx_old = patch
                            breaks.extend(
                                b + delta for b in heal_info["breaks"][j_old + 1 :]
                            )
                            block_tops.extend(
                                t + delta for t in heal_info["tops"][idx_old + 1 :]
                            )
                            block_positions.extend(
                                p + heal_info["chars"]
                                for p in heal_info["positions"][idx_old + 1 :]
                            )
                            old_b_pos = block.position() - heal_info["chars"]
                            for h in heal_info["hits"]:
                                try:
                                    if h[2].lastPosition() >= old_b_pos:
                                        self._table_hits.append(
                                            (h[0] + delta, h[1] + delta, h[2])
                                        )
                                except RuntimeError:
                                    pass
                            break  # healed: stop scanning

            block = block.next()

        if current_table is not None:
            self._flush_table(
                breaks,
                current_table,
                table_top,
                table_bottom,
                table_pad,
                row_extents,
            )

        if last_bottom > breaks[-1]:
            breaks.append(last_bottom)
        if len(breaks) == 1:
            breaks.append(max(last_bottom, 1.0))
        self._page_breaks = breaks
        self._block_tops = block_tops
        self._block_positions = block_positions
        self._last_edit_from = None
        self._scan_block_count = doc.blockCount()
        self._scan_dirty = False
        self._char_delta = 0
        self._scan_state = None
        self._scan_hits_backup = None
        self._scan_chunk_timer.stop()
        self._apply_paginated_bookkeeping()
        self.viewport().update()

    def _split_long_block(self, block, top, bottom, breaks, content_h):
        """Split a block taller than one page at line boundaries."""
        line_layout = block.layout()
        line_count = line_layout.lineCount() if line_layout is not None else 0
        page_start = breaks[-1]
        if line_count <= 1:
            while bottom > page_start + content_h + 0.01:
                page_start += content_h
                breaks.append(page_start)
            return
        for index in range(line_count):
            line = line_layout.lineAt(index)
            line_top = top + line.y()
            line_bottom = line_top + max(float(line.height()), 1.0)
            if line_bottom <= page_start + content_h + 0.01:
                continue
            if line_top > page_start + 0.01:
                breaks.append(line_top)
                page_start = line_top
            while line_bottom > page_start + content_h + 0.01:
                page_start += content_h
                breaks.append(page_start)
        while bottom > page_start + content_h + 0.01:
            page_start += content_h
            breaks.append(page_start)

    def _table_row_bounds(self, row_extents, table_top, table_bottom, pad):
        """Row-split candidates: content top of each row (row 0 excluded).

        Each candidate sits just above a row's content, so a page break
        placed there never cuts the row's text. Cells spanning several rows
        are attributed to their starting row only.
        """
        unique = set()
        for row, ext in row_extents.items():
            if row == 0:
                continue
            y = ext[0] - pad
            if table_top < y < table_bottom:
                unique.add(y)
        return sorted(unique)

    def _flush_table(self, breaks, frame, table_top, table_bottom, pad, row_extents):
        """Closes a finished table: hit record + row-aligned page breaks."""
        content_h = self.content_height
        self._table_hits.append((table_top, table_bottom, frame))
        if table_bottom <= breaks[-1] + content_h:
            return
        if table_bottom - table_top <= content_h:
            if table_top > breaks[-1]:
                breaks.append(table_top)
            return
        row_bounds = self._table_row_bounds(row_extents, table_top, table_bottom, pad)
        i = 0
        y = breaks[-1]
        while table_bottom - y > content_h:
            limit = y + content_h
            best = y
            while i < len(row_bounds) and row_bounds[i] <= limit:
                best = row_bounds[i]
                i += 1
            if best > y:
                breaks.append(best)
                y = best
            else:
                y += content_h
                breaks.append(y)

    def get_page_count(self):
        if not self.is_paginated:
            return 1
        return max(1, len(self._page_breaks) - 1)

    def total_document_height(self):
        """Full document height in page-space (the widget shows a window)."""
        return max(1.0, self._total_document_height)

    def set_virtual_y(self, virtual_y):
        """Moves the page window: page i is painted at (i * step - virtual_y)."""
        virtual_y = max(0.0, float(virtual_y))
        if abs(virtual_y - self._virtual_y) >= 1.0:
            self._virtual_y = virtual_y
            self._sync_internal_scrollbar()
            self.viewport().update()

    def _sync_internal_scrollbar(self):
        """Pins Qt's internal scrollbar to the virtual window."""
        sb = self.verticalScrollBar()
        target = int(self._virtual_y)
        if sb.maximum() < target:
            sb.blockSignals(True)
            sb.setRange(0, target)
            sb.blockSignals(False)
        if sb.value() != target:
            sb.blockSignals(True)
            sb.setValue(target)
            sb.blockSignals(False)

    def _pin_internal_scroll(self, value):
        """Reverts internal scroll attempts (ensureCursorVisible etc.)."""
        if value != int(self._virtual_y):
            self._sync_internal_scrollbar()
            self.viewport().update()

    def _ensure_cursor_in_host_view(self):
        """Scrolls the host view when typing leaves the visible range."""
        view = getattr(self, "_host_view", None)
        if view is None or not self.is_paginated:
            return
        if len(self._page_breaks) < 2:
            return
        cr = self.cursorRect()
        doc_y = cr.y() + self.verticalScrollBar().value()
        page_idx = len(self._page_breaks) - 2
        for bi in range(len(self._page_breaks) - 1):
            if self._page_breaks[bi] <= doc_y < self._page_breaks[bi + 1]:
                page_idx = bi
                break
        step = self.page_height + self.page_spacing
        y_in_page = doc_y - self._page_breaks[page_idx]
        scene_y = self._host_top_margin + y_in_page + (page_idx * step) + self.margin
        scene_top = view.mapToScene(0, 0).y()
        scene_bottom = view.mapToScene(0, view.viewport().height()).y()
        if scene_y < scene_top + 40 or scene_y > scene_bottom - 40:
            # Minimal scroll to bring the cursor into view: centerOn
            # jumps the whole viewport while typing at page ends.
            view.ensureVisible(
                QRectF(QPointF(0.0, scene_y - 20.0), QSizeF(2.0, 40.0)),
                0,
                40,
            )

    def _event_to_doc(self, event):
        pos = event.position()
        step = self.page_height + self.page_spacing

        page_y = pos.y() + self._virtual_y
        page_index = int(page_y / step)
        num_pages = self.get_page_count()
        if page_index >= num_pages:
            page_index = num_pages - 1
        page_start = self._page_breaks[page_index]
        doc_y = page_y - self.margin - (page_index * step) + page_start

        return pos.x() - self.margin, max(0.0, doc_y)

    def _cursor_for_doc_point(self, x, y):
        for top, bottom, table in self._table_hits:
            if top <= y < bottom:
                rows = table.rows()
                row_h = max(1.0, (bottom - top) / max(1, rows))
                row = max(0, min(rows - 1, int((y - top) / row_h)))
                cols = table.columns()
                col_w = max(1.0, self.content_width / max(1, cols))
                col = max(0, min(cols - 1, int(x / col_w)))
                return table.cellAt(row, col).firstCursorPosition()
        return self._cursor_for_text_point(x, y)

    def _cursor_for_text_point(self, x, y):
        """Own paragraph hit-test from the block map."""
        tops = self._block_tops
        if not tops:
            return self.cursorForPosition(QPoint(int(x), int(y)))
        i = bisect.bisect_right(tops, y) - 1
        i = max(0, min(i, len(tops) - 1))
        block = self.document().findBlock(self._block_positions[i])
        if not block.isValid():
            return self.cursorForPosition(QPoint(int(x), int(y)))
        block_layout = block.layout()
        origin = block_layout.position()
        y_local = y - origin.y()
        x_local = x - origin.x()
        line = None
        count = block_layout.lineCount()
        for li in range(count):
            ln = block_layout.lineAt(li)
            if ln.y() <= y_local < ln.y() + ln.height():
                line = ln
                break
        if line is None and count > 0:
            if y_local <= 0:
                line = block_layout.lineAt(0)
            else:
                line = block_layout.lineAt(count - 1)
        if line is None:
            return self.cursorForPosition(QPoint(int(x), int(y)))
        offset = line.xToCursor(float(x_local))
        cursor = QTextCursor(self.document())
        cursor.setPosition(block.position() + max(0, int(offset)))
        return cursor

    def mousePressEvent(self, event):
        if self.is_paginated and event.button() == Qt.MouseButton.LeftButton:
            x, y = self._event_to_doc(event)
            c = self._cursor_for_doc_point(x, y)
            if c is not None:
                self._sel_anchor = c.position()
                c.setPosition(self._sel_anchor, QTextCursor.MoveMode.MoveAnchor)
                self.setTextCursor(c)
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (
            self.is_paginated
            and event.buttons() & Qt.MouseButton.LeftButton
            and self._sel_anchor is not None
        ):
            x, y = self._event_to_doc(event)
            c = self._cursor_for_doc_point(x, y)
            if c is not None:
                new_pos = c.position()
                anchor = self._sel_anchor
                c.setPosition(anchor, QTextCursor.MoveMode.MoveAnchor)
                c.setPosition(new_pos, QTextCursor.MoveMode.KeepAnchor)
                self.setTextCursor(c)
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._sel_anchor = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.is_paginated and event.button() == Qt.MouseButton.LeftButton:
            x, y = self._event_to_doc(event)
            c = self._cursor_for_doc_point(x, y)
            if c is not None:
                c.select(QTextCursor.SelectionType.WordUnderCursor)
                self.setTextCursor(c)
                return
        super().mouseDoubleClickEvent(event)

    def insertFromMimeData(self, source):
        """Blocks pastes that would cross the engine layout wall."""
        if self._layout_limit_hit:
            self.layoutLimitReached.emit()
            return
        projected = self.document().size().height() + self._estimate_mime_height(source)
        if projected > self._layout_height_limit * 0.98:
            self._layout_limit_hit = True
            self.layoutLimitReached.emit()
            return
        super().insertFromMimeData(source)

    def _estimate_mime_height(self, source):
        """Rough height estimate of pasted content (px, from doc averages)."""
        text = source.text()
        if not text:
            return 0.0
        chars = max(1, self.document().characterCount())
        per_char = self.document().size().height() / chars
        return per_char * len(text)

    def keyPressEvent(self, event):
        if self._layout_limit_hit:
            # Deletion, undo, cut and navigation must stay usable so the
            # user can shrink the document back below the wall.
            text = event.text()
            if text and text != "\b":
                self.layoutLimitReached.emit()
                return
        if not self.isReadOnly():
            if not self.is_draft_mode and self.is_paginated:
                self.is_draft_mode = True
                self.clearMask()
                self.viewport().update()
            self.draft_timer.start()
        super().keyPressEvent(event)
        if self.is_draft_mode and self.is_paginated:
            if self.document().blockCount() <= 200:
                self._compute_page_breaks()
                self.viewport().update()
            self._ensure_cursor_in_host_view()

    def exit_draft_mode(self):
        if self.is_draft_mode:
            self.is_draft_mode = False
            self.layout_timer.stop()
            self.layout_timer.setInterval(100)
            self.needs_mask_rebuild = True
            self.update_layout()
            self.viewport().update()
            self._ensure_cursor_in_host_view()

    def update_layout(self):
        self._check_layout_limit()

        if self.is_paginated:
            self._compute_page_breaks()
            self._apply_paginated_bookkeeping()
        else:
            doc_height = self.document().size().height()
            effective_height = max(doc_height, self.content_height)
            total_height = effective_height + 40
            self._total_document_height = total_height
            new_height = int(min(total_height, self._virtual_window_height))

            height_changed = self.height() != new_height
            if height_changed:
                self.setFixedHeight(new_height)
            total_changed = total_height != self._last_total_height
            if height_changed or total_changed:
                self.heightChanged.emit(new_height)
            self._last_total_height = total_height

            num_pages = self.get_page_count()
            if num_pages != self.last_page_count:
                self.last_page_count = num_pages
                self.pageCountChanged.emit(num_pages)

        self._sync_internal_scrollbar()
        self.viewport().update()

    def wheelEvent(self, event):
        view = getattr(self, "_host_view", None)
        delta = event.angleDelta().y()
        if view is not None and delta:
            sb = view.verticalScrollBar()
            sb.setValue(sb.value() - (delta // 3))
            event.accept()
            return
        event.ignore()

    def zoomIn(self):
        pass

    def zoomOut(self):
        pass

    def paintEvent(self, event):
        if not self.is_paginated:
            super().paintEvent(event)
            return

        num_pages = self.get_page_count()
        step = self.page_height + self.page_spacing
        virtual_y = self._virtual_y

        layout = self.document().documentLayout()
        cursor = QTextCursor(self.textCursor())

        painter = QPainter(self.viewport())
        visible_rect = event.rect()

        painter.fillRect(visible_rect, self.desk_color)

        start_page = max(0, int((visible_rect.top() + virtual_y) / step))
        end_page = min(num_pages, int((visible_rect.bottom() + virtual_y) / step) + 1)

        if not self.is_draft_mode:
            shadow_offset = 4.0
            for i in range(start_page, end_page):
                y_offset = i * step - virtual_y

                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 60))
                painter.drawRect(
                    QRectF(
                        shadow_offset,
                        y_offset + shadow_offset,
                        self.page_width,
                        self.page_height,
                    )
                )

                page_rect = QRectF(0, y_offset, self.page_width, self.page_height)
                painter.setBrush(self.page_color)
                painter.drawRect(page_rect)
        else:
            for i in range(start_page, end_page):
                y_offset = i * step - virtual_y
                page_rect = QRectF(0, y_offset, self.page_width, self.page_height)
                painter.setBrush(self.page_color)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawRect(page_rect)

        selections = list(self.extraSelections())
        if cursor.hasSelection():
            sel = QAbstractTextDocumentLayout.Selection()
            sel.cursor = cursor
            fmt = QTextCharFormat()
            fmt.setBackground(
                QBrush(self.palette().color(QPalette.ColorRole.Highlight))
            )
            fmt.setForeground(
                QBrush(self.palette().color(QPalette.ColorRole.HighlightedText))
            )
            sel.format = fmt
            selections.append(sel)
        paint_context = QAbstractTextDocumentLayout.PaintContext()
        paint_context.palette = self.palette()
        paint_context.selections = selections

        for i in range(start_page, end_page):
            y_offset = i * step - virtual_y
            if i + 1 >= len(self._page_breaks):
                continue
            document_y_start = self._page_breaks[i]
            document_y_end = self._page_breaks[i + 1]
            if (
                self.is_draft_mode
                and i + 2 == len(self._page_breaks)
                # Frontier extension only near the end: document().size()
                and cursor.position() > self.document().characterCount() - 3000
            ):
                document_y_end = max(document_y_end, self.document().size().height())

            painter.save()
            painter.setClipRect(
                QRectF(
                    self.margin,
                    y_offset + self.margin,
                    self.content_width,
                    document_y_end - document_y_start,
                )
            )
            painter.translate(self.margin, y_offset + self.margin - document_y_start)

            paint_context.clip = QRectF(
                0,
                document_y_start,
                self.content_width,
                document_y_end - document_y_start,
            )
            layout.draw(painter, paint_context)
            painter.restore()

        if self.hasFocus() and not self.isReadOnly() and self.cursor_visible:
            cr = self.cursorRect()
            doc_y = cr.y() + self.verticalScrollBar().value()

            page_idx = len(self._page_breaks) - 2
            for bi in range(len(self._page_breaks) - 1):
                if self._page_breaks[bi] <= doc_y < self._page_breaks[bi + 1]:
                    page_idx = bi
                    break

            if start_page <= page_idx < end_page:
                y_in_page = doc_y - self._page_breaks[page_idx]
                # Frontier typing (stale breaks): clamp into the content
                # area instead of hanging below the page edge.
                y_in_page = min(y_in_page, self.content_height)
                screen_y = y_in_page + (page_idx * step) + self.margin - virtual_y

                painter.setPen(QColor(0, 0, 0))
                painter.drawLine(
                    int(cr.left() + self.margin),
                    int(screen_y),
                    int(cr.left() + self.margin),
                    int(screen_y + cr.height()),
                )

        painter.end()
