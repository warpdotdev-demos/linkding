# LIN-14: Search beyond the current bundle

## Summary

Keep bundle-scoped search as the default. Add a visible scope selector beside search so a user can search outside the bundle without losing its context. “All bookmarks” means all of the user's bookmarks in the current Active or Archive section, subject to the separate search filters.

- Work item: [LIN-14](https://warp-se-demo.atlassian.net/browse/LIN-14).
- Status: proposed specification; implementation requires approval of this written spec.
- Consent: “Yes let's write up a short spec” (Teams message `1796828609216`).
- Interview: “Agreed with your recommendations. Let's go with all first options.” (Teams message `1796828947070`). This approves the five choices below, not the written spec.

## Product behavior

1. In an owned bundle on the Bookmarks or Archived bookmarks page, show a native selector labeled “Search scope” beside the search input. Its options are “This bundle” and “All bookmarks”. Select “This bundle” initially. Do not add this selector to Shared bookmarks or a page without an owned bundle.
2. Changing the selector submits the current search. Keep the typed query, explicit query tags, sort, and separate unread/shared/date filters. Start at the first results page and close any details panel. Enter in the search input also submits the selected scope.
3. “This bundle” keeps the existing intersection of bundle constraints and search criteria. “All bookmarks” bypasses every bundle constraint: bundle text, required/optional/excluded tags, unread state, and sharing state. It does not bypass separate search filters, ownership, or access checks.
4. Do not mix Active and Archive results. On Bookmarks, “All bookmarks” excludes archived records. On Archived bookmarks, it includes only archived records. Keep the section heading and show helper text: “Search stays in this section and keeps search filters.”
5. Keep the current bundle selected while showing broader results. Switching to “This bundle” reapplies that bundle using the current query and filters. Do not restore an older query.
6. Keep scope through nonempty search submissions, pagination, tag links, search-preference Apply/Save, details open/close, edit return, item actions, bulk actions, and Turbo list refreshes. Results, counts, tag cloud, and query-based actions must use the same effective scope.
7. Submitting an empty or whitespace-only query resets to “This bundle”. Removing a tag resets scope only when the remaining query is empty. Opening any bundle starts its normal bundle-scoped view. Do not save scope in a profile, session, or local storage.
8. Back and Forward restore each URL's scope and query. Reloading or copying a results URL preserves its effective state. Existing empty-results and invalid-query behavior stays unchanged.

## Technical design

- Current state: `BookmarkSearch.from_request` resolves an owned bundle (`bookmarks/models.py:337`); `BookmarkSearchForm` preserves it as hidden GET state (`bookmarks/forms.py:294`). The search template submits that form (`bookmarks/templates/bookmarks/search.html:3`). `_base_bookmarks_query` applies the bundle after the other filters (`bookmarks/queries.py:230`).
- Add `scope` to `BookmarkSearch` and its form/URL serialization. Accept `bundle` and `all`; default to `bundle`. Keep `bundle=<id>` in both scopes so the return context survives. Example: `?bundle=7&q=python&scope=all`.
- Make scope parsing an explicit opt-in for Active/Archive web requests, including their action/update paths (`bookmarks/views/bookmarks.py`). Keep the default `BookmarkSearch.from_request` behavior for API and Shared requests: ignore `scope`. Update `bookmark_search` (`bookmarks/templatetags/bookmarks.py:12`) to render one editable scope control, not a duplicate hidden field.
- Treat `all` as effective only for a resolved owned bundle with a nonempty, non-whitespace query in an Active/Archive context. Missing/unknown scope, missing/foreign/deleted bundle, and an empty query fall back to existing behavior. Scope must not become a saved search preference.
- In `_base_bookmarks_query`, skip only `_filter_bundle` when broader scope is effective. Keep owner filtering, query parsing, separate filters, sorting, and the Active/Archive wrappers unchanged (`bookmarks/queries.py:33-57,230-320`). Both search parsers must obey the same scope rule.
- Carry normalized state through `RequestContext` URLs and list/detail/action return URLs (`bookmarks/views/contexts.py:39-78,197-289,570-582`). Preserve the bundle ID in `BundlesContext` (`bookmarks/views/contexts.py:648`). Fresh bundle links must omit `scope=all`.
- Update the search form/template and its layout styles. Use existing select styling, a programmatic label, visible focus, and wrapping on narrow screens. Submit the existing GET form on a selector change; do not introduce a second results view or change the search input's autocomplete keyboard handling.

## Decisions

The requester chose the first option in each interview pair:

- **Visible selector**, not a secondary “Search all” action: makes the active scope explicit; costs horizontal space.
- **Current section only**, not combined Active/Archive: preserves intentional archive navigation; “All bookmarks” is not archive-inclusive.
- **Keep separate filters**, not clear them: changes only bundle restrictions; another filter can still exclude a match.
- **Keep bundle context**, not leave for ordinary results: makes switching back direct; requires carrying scope and bundle in URLs.
- **Reset on an empty query or bundle navigation**, not persist until manually switched: makes broader scope a temporary escape; users must select it again for a later search.

## Assumptions and out of scope

- Implementation-level assumptions: changing the selector submits immediately; whitespace counts as an empty query; removing a tag follows the empty-query rule. These make the approved reset behavior deterministic.
- Leave autocomplete suggestions, recent-search storage, API contracts, feeds, search syntax, and ranking unchanged. They are not the submitted results workflow addressed here.
- Do not add a default-bundle setting, saved scope preference, combined archive search, new permissions, or schema migration.

## Validation criteria

- Add tests beside existing model/form/query/index/archive coverage. Run `uv run pytest bookmarks/tests/test_bookmark_search_model.py bookmarks/tests/test_bookmark_search_form.py bookmarks/tests/test_queries.py bookmarks/tests/test_bookmark_index_view.py bookmarks/tests/test_bookmark_archived_view.py -q`.
  - Use same-query matches inside and outside a bundle, archived matches, and another user's private and shared matches. Assert exact result IDs and tag-cloud tags in each scope and section. Other users' records must remain absent.
  - Cover every bundle constraint independently. In broader scope, assert that separate unread/shared/added-since/modified-since filters, explicit query tags, and sort still apply. Exercise current and legacy search.
  - Assert URL/form round trips, retained bundle selection, both scope transitions, page/details reset on scope change, empty/whitespace/last-tag reset, fresh bundle navigation, and unchanged profile preferences after Save.
  - Cover missing/unknown scope, foreign/deleted bundle IDs, invalid queries, empty results, and absence of the selector outside owned bundle views. Assert API/Shared requests ignore `scope`. Verify retained state on pagination/details/edit/action URLs, bulk/query actions, and Turbo refreshes.
- Run `make lint`, `make test`, and `npm run build` during implementation. Do not treat this spec-only commit as proof that the feature passes.
- After a successful build, use the computer-use tool on the running app. Record a video of scoped search, broader search finding an outside-bundle match, switching back, pagination/details/action return, empty-query reset, fresh bundle navigation, and Back/Forward. Exercise the selector using only the keyboard. Inspect a narrow viewport for wrapping, readable labels/helper text, and visible focus. Include the recording in this same PR's description; add a screenshot of the broader-results state.
- Approval of this written spec must be recorded before implementation starts. Add implementation commits and verification evidence to this same branch and PR.
