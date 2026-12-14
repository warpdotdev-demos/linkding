# Bundle and all-bookmarks search

## Summary

Add an explicit search scope to bundle views. Preserve bundle-scoped search. Let the user search outside the bundle without leaving it first. Keep the current section, filters, sort, and authorization rules.

- Work item: [LIN-12](https://warp-se-demo.atlassian.net/browse/LIN-12).
- Killian Jackson consented to a short spec: “Yes let's create a short spec” (Teams message `1796793189156`, 2026-12-09T05:13:09Z).
- Killian selected all four recommendations below: “Agree with your recommendations. All A” (Teams message `1796793550632`, 2026-12-09T05:19:10Z).
- These replies authorize this draft, not implementation. Spec approval is pending.

## Product behavior

1. When a valid user-owned bundle is in the URL, show a native select beside the search input. Give it the accessible name **Search scope** and the options **This bundle** and **All bookmarks**. Default to **This bundle** on existing bundle URLs.
2. Keep the ordinary search submission. Selecting a scope prepares the next search; it does not navigate. Submit with Enter in the search input or a visible **Search** submit button. Use the current input value, including text that the user has not submitted before.
3. **This bundle** applies the query and every bundle rule. **All bookmarks** applies the same query but none of the bundle rules, including the bundle's text, tag, unread, and shared rules.
4. **All bookmarks** means all matching bookmarks in the current section, subject to current filters. Active still excludes archived and other users' bookmarks. Archive still contains only the user's archived bookmarks. Shared keeps its existing sharing visibility and selected-user rules. Do not create a union of these sections or change Shared's existing archive behavior.
5. In all scope, retain the source bundle ID and name as navigation context. Show `Bundle: NAME` by the scope control, where NAME is the escaped bundle name, including when the sidebar is hidden. Keep **All bookmarks** visibly selected. Show helper text: “All bookmarks in this section. Current filters still apply.” Keep the section heading visible. Switching to **This bundle** and submitting restores that bundle's rules with the same query.
6. Preserve `user`, `sort`, `shared`, `unread`, `modified_since`, and `added_since`, including effective saved search preferences. Do not clear a filter to produce more results. A bundle rule and a search filter are separate constraints; all scope removes only the former.
7. Reload, pagination, tag links, preference application, and bookmark details/edit return links retain the bundle context and scope. New searches and scope submissions reset to page 1 and close details. Back/Forward restore the URL's submitted scope and query. Following an existing bundle sidebar link starts that bundle's normal default-scoped view.
8. Bookmark autocomplete uses the selected scope, current section, current query, and the same effective filters/sort as submission. Update its scope before submission. Clear obsolete bookmark suggestions when scope changes; late responses from the previous scope must not replace current suggestions. Recent-query and tag completion remain unchanged.
9. With no valid bundle context, retain ordinary unbundled search and omit the selector. A missing, deleted, malformed, or foreign bundle ID must not reveal bundle names or rules or crash the page. Treat that ID as absent.
10. Keep the select, input, submit button, and preferences control usable by keyboard and touch. Keep visible focus indicators. At 375px and desktop widths, allow controls to wrap without clipping labels, covering suggestions, or causing horizontal page scrolling. Scope remains available when the bundle sidebar is hidden.

## Technical design

- Extend `BookmarkSearch` in `bookmarks/models.py:224` with a non-persisted `scope` parameter: `bundle` or `all`. Add it to `params` and `defaults`, not `preferences`. Missing, empty, or unknown scope values resolve to `bundle`. Serialize `scope=all` only with a valid owned bundle; omit the default value.
- Keep `bundle` as the owned `BookmarkBundle` object resolved by `BookmarkSearch.from_request` (`bookmarks/models.py:329`). Do not clear it to implement all scope. Normalize invalid bundle input before ORM lookup. Without a valid bundle, scope has no effect and does not serialize.
- URL examples: `?bundle=12&q=python` is bundle-scoped; `?bundle=12&scope=all&q=python` is all-scoped. Both stay on their original Active, Archive, or Shared route. The URL, not session or local storage, is the submitted source of truth.
- In `bookmarks/queries.py:268`, apply `_filter_bundle` only when a bundle exists and scope is `bundle`. Keep the rest of `_base_bookmarks_query` and all three section entry points unchanged. Use this same condition for result lists, result counts, tag clouds, autocomplete, and existing query-wide actions.
- Add the scope field to `BookmarkSearchForm` (`bookmarks/forms.py:248`). Make it editable alongside `q` in `bookmarks/templatetags/bookmarks.py:12`; keep it hidden in preference/user forms so their submissions retain it. Never render duplicate scope inputs in one form.
- Render the selector, helper, and visible submit in `bookmarks/templates/bookmarks/search.html:3`. Preserve the bundle hidden field. Adjust `bookmarks/styles/bookmark-page.css:48` for the additional controls.
- Pass the resolved bundle context, selected scope, and effective search parameters into `bookmarks/frontend/components/search-autocomplete.js:14`. Extend `loadSuggestions` (`:134`) to use them. Keep its existing section-specific API path and five-bookmark limit. Reuse the existing list APIs and their permission checks (`bookmarks/api/routes.py:58`); do not add a separate global endpoint.
- Reuse query propagation in `RequestContext.get_url` (`bookmarks/views/contexts.py:56`) and `search_action` (`bookmarks/views/bookmarks.py:196`). Keep bundle navigation context separate from whether its filter is applied. A shared URL with an owned bundle must show its search scope even though Shared has no bundle sidebar.
- No database migration, new preference, or dependency is required.

## Decisions

| Decision | Selected option and reason | Alternative and trade-off |
| --- | --- | --- |
| Control | Scope select beside search; one explicit scope governs submission and suggestions. | A separate Search all action saves a selection step but leaves the typing/suggestion scope unclear. |
| Result context | Retain bundle identity, mark all scope, and switch back with the same query. | Leaving the bundle is simpler but requires Back or reselection and loses the in-place workflow. |
| Global boundary | Remove only bundle rules in the current section; preserve existing ownership/sharing checks. | Mixing active, archive, and shared results broadens discovery but changes existing section semantics. |
| Filters and suggestions | Keep filters/sort; autocomplete matches the selected scope. | Resetting filters can show more matches but discards user intent. Existing unscoped suggestions can promise results the search excludes. |
| State | Explicit URL parameter; no saved scope. | A saved preference reduces repeated choices but makes old bundle links and defaults unpredictable. |

## Assumptions for approval

- **A1 — Submission:** Selecting scope does not submit automatically. A visible ordinary Search button supports pointer/touch use. This avoids navigation when keyboard users inspect the select options.
- **A2 — Context:** The existing bundle sidebar can retain its source-bundle highlight in all scope. The visible scope select and helper explain that its filter is off; no second return control is added.
- **A3 — Compatibility:** Invalid scope falls back to bundle scope. Invalid bundle context falls back to the existing unbundled section, not an error screen. No authorization boundary changes.

## Out of scope

- Saved scope or default-bundle preferences.
- Combining sections, changing query syntax, changing bundle definitions, or redesigning search preferences.
- Scope-filtering recent-query history or tag-name completion.
- New navigation for bundles on Shared, beyond retaining an owned bundle already present in the URL.

## Validation criteria

Use fixtures with matching bookmarks inside/outside the bundle, a nonmatching bookmark, archived matches, another user's private matches, authorized shared matches, and a foreign bundle. Include a bundle with tag, unread, and shared rules. These are implementation acceptance tests, not claims that this draft has implemented them.

| Check | Required executable proof |
| --- | --- |
| Scope parsing and serialization | Extend `bookmarks/tests/test_bookmark_search_model.py`: default/explicit bundle, all with owned bundle, invalid scope, absent/deleted/malformed/foreign bundle, URL round-trip, and exclusion from saved preferences. |
| Form state | Extend `bookmarks/tests/test_bookmark_search_form.py` and `test_bookmark_search_tag.py`: one editable scope control, retained hidden bundle/scope in secondary forms, correct selection, label, and helper. |
| Result parity and authorization | Extend `test_bookmark_index_view.py`, `test_bookmark_archived_view.py`, `test_bookmark_shared_view.py`, `test_bookmarks_api.py`, and `test_bookmarks_api_permissions.py`: bundle intersection versus all scope, bundle-rule removal only, current-section boundaries, explicit filters/date bounds/sort, saved preferences, tag-cloud parity, private-bookmark exclusion, and anonymous Shared visibility. |
| URL/navigation and actions | In the view tests above, assert both scopes across pagination, preference POST, tag links, details close/edit return, and bulk-select-across query results; changing scope/search resets page/details and never saves scope. |
| Interactive regression | Add `bookmarks/tests_e2e/e2e_test_search_scope.py`: keyboard and pointer submission with unsubmitted query text, both scopes, autocomplete before/after a scope change, stale-response rejection, reload, pagination, Back/Forward, and returning to This bundle with the same query. |
| Automated commands | Run `uv run pytest bookmarks/tests/test_bookmark_search_model.py bookmarks/tests/test_bookmark_search_form.py bookmarks/tests/test_bookmark_search_tag.py bookmarks/tests/test_bookmark_index_view.py bookmarks/tests/test_bookmark_archived_view.py bookmarks/tests/test_bookmark_shared_view.py bookmarks/tests/test_bookmarks_api.py bookmarks/tests/test_bookmarks_api_permissions.py -q`, then `make lint`, `npm run build`, and `make e2e`. |
| Visual proof | After a successful frontend build, use `computer_use` on the running app. Record video showing a bundle query, scope-matched suggestions, all-scope results outside the bundle, retained query/filter/sort, reload/pagination, and switching back. Capture final all-scope desktop and 375px screenshots showing the selected scope, helper, bundle context, and unclipped controls. Put the recording above screenshots in the same PR description; do not commit media. |

Triage already ran the model/form/index baseline: 36 passed in 6.70s. This spec-only change does not replace that baseline or require a running app. Implement on this draft PR's branch only after the requester explicitly approves this spec.
