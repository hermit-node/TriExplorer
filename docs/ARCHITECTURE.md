# TriExplorer code map

Find a feature by responsibility. Do not put feature logic back into main.py.

## Boot and UI

| File | Change here when you need to... |
| --- | --- |
| main.py | Change how the application starts (entry point only). |
| triexplorer/ui/explorer.py | Change window creation, shared state, worker submission, shutdown, Qt startup. |
| triexplorer/controllers/layout.py | Change window layout, toolbar, pane containers, mode wiring. |
| triexplorer/controllers/sidebar.py | Change Quick Access pins, sidebar tree, folder expansion. |
| triexplorer/controllers/navigation.py | Change history, directory refresh, watcher, folder-size UI. |
| triexplorer/controllers/selection.py | Change selection, context menus and open-file behavior. |
| triexplorer/controllers/file_actions.py | Change clipboard, sequential rename, file operations UI. |
| triexplorer/controllers/archive_actions.py | Change extraction queue, ZIP password prompts and reuse. |
| triexplorer/controllers/duplicate_actions.py | Change SHA and ZIP/folder matching, cleanup workflows. |
| triexplorer/controllers/preview.py | Change image-preview lifecycle, cancel, animation. |
| triexplorer/ui/panels.py | Change table columns, sorting, filters, row rendering, inline editor. |
| triexplorer/ui/stylesheet.py | Change the Qt palette and the application QSS stylesheet. |
| triexplorer/ui/app_icons.py and assets/ | Change taskbar icon or Windows AppUserModelID. |

Controller modules currently use feature mixins. They share the Explorer instance,
rather than independently scoped controller dependencies. This is an intentional
behavior-preserving first step, not yet fully decoupled composition. Each
controller explicitly imports its dependencies; avoid circular imports.

## Filesystem engines and configuration

| File | Responsibility |
| --- | --- |
| triexplorer/core/settings.py | Authority for settings.ini, defaults, cache path, network-trash name. |
| settings.example.ini | Documented editable INI defaults. |
| triexplorer/core/filters.py | File-extension categories and pane presets. |
| triexplorer/core/file_types.py | Qt-independent Entry, normalized, readable_size definitions. |
| triexplorer/services/filesystem.py | Enumeration, safe transfers and path validation. |
| triexplorer/services/recycle.py | Network-share trash, Windows recycling and restore. |
| triexplorer/services/archive.py | ZIP creation, validation, extraction and batch helpers. |
| triexplorer/services/duplicates.py | Size, sample and SHA matching plus SHA cache. |
| triexplorer/services/archive_matches.py | ZIP versus extracted folder SHA verification. |
| triexplorer/services/folder_sizes.py | SQLite folder-size cache. |
| triexplorer/core/workers.py | Generic Qt background job wrapper. |
| triexplorer/core/appcore.py | Compatibility imports ONLY; put no new behavior here. |

## Flow and invariants

- main.py -> triexplorer/ui/explorer.py -> triexplorer/controllers/ -> triexplorer/services/.
- triexplorer/core/file_types.py and triexplorer/core/filters.py are independent of Qt.
- settings.ini is user-local state and is gitignored.
- assets/triexplorer.svg is editable art. assets/triexplorer.ico contains
  PNG-backed icon resources in sizes from 16 through 256 pixels.
- SHA duplicate and ZIP/folder cleanup require verification before recycling.
- Network trash remains on its source share; there is no direct-delete fallback.
- Collapsed image previews do not decode new images.

## Validate before committing

Run in the project directory on KHzz:

    $env:QT_QPA_PLATFORM="offscreen"
    $env:QT_QPA_FONTDIR="C:\Windows\Fonts"
    py -3.14 -B -m unittest discover -s tests -t .

Check startup from the KH24 mapped checkout and keep both icon assets together.

## Additional feature modules

- triexplorer/ui/recycle_dialog.py: combined recycle bin UI.
- triexplorer/ui/status_history.py: collapsible status history.
- triexplorer/core/portable_ini.py: portable atomic settings writes.
- triexplorer/core/runtime_paths.py: source and frozen resource/state paths.
- triexplorer/services/iso_reader.py and native_recycle.py: ISO filesystem access and native Windows recycle operations.
- triexplorer/batch_rename/: rename rules, preview, execution and undo history.
- triexplorer/diagnostics/debugmode.py: isolated diagnostic mode.
- tests/: regression tests; run discovery from the project root.

## Folder tabs and mouse navigation

- triexplorer/controllers/tabs.py owns per-tab history and filter state, tab switching,
  close/new behavior and modifier-opening for sidebar folders.
- triexplorer/ui/panels.py emits folder double-click signals and renders the relative
  Path column without changing the underlying absolute PATH_ROLE.
- triexplorer/controllers/selection.py builds path-cell context menus separately
  from displaying them, allowing non-modal GUI tests.
- triexplorer/ui/explorer.py catches mouse Back/Forward buttons through the Qt
  application event filter, scoped to the Explorer descendants.
- tests/test_navigation_tabs.py tests mouse navigation, tabs and path copying.

## Name similarity grouping

triexplorer/core/similar_names.py groups by case-insensitive whole-word
basename overlap. The denominator is the larger basename's total word-character
weight, and a match must reach >=60%. Files ignore their final extension, but
folders use the entire name. Conflicting four-or-more-digit build/year tokens
exclude otherwise similar names. Group anchors are stable (alphabetical);
other group members must match their anchor to prevent transitive chains.

PaneFilter in triexplorer/ui/panels.py stores pane-local source-row sort
ranks and labels for the Similarity column without reordering the Files model.
An indexed prefix filter avoids quadratic candidate evaluation for unrelated
names. Queued group refreshes follow model reset/row changes; pure metadata
changes are skipped. LayoutMixin persists the toggle per pane and exposes it
only in the All items preset. Grouping does not change file-operation paths.
Tests: tests/test_similar_names.py.

### Folder-tab close button

The stock Windows Qt tab-close glyph was positioned too close to the tab's
right edge. TabsMixin uses a padded QWidget+QToolButton installed at
QTabBar.RightSide for each tab, with a fixed 15-pixel inset. The handler
looks up the tab index when clicked, so drag-to-reorder doesn't close a
stale index. tests/test_navigation_tabs.py verifies physical separation
and closing the correct tab after reordering.
