# LIN-13: Search all bookmarks from a bundle

## Summary

Keep bundle-scoped search and add a separate **Search all bookmarks** action.
The action searches the user's non-archived bookmarks outside bundle constraints.
It opens the normal unbundled results page in the same tab.
Work item: [LIN-13](https://warp-se-demo.atlassian.net/browse/LIN-13).

## Agreement and approval

- Spec consent: agreed. Killian Jackson wrote “Yes let's create a short spec”
  in Teams message `1796795576042` on 2026-12-09.
- Interview aligned: the requester accepted all five recommendations with
  “I agreed with your recommendations. Go ahead with the spec” in Teams
  message `1796795803998` on 2026-12-09.
- Committed-spec approval: pkillianjackson approved commit
  `453fd26da00ba8083fcfcd25e713e39ef2c3a434` with “Spec LGTM” on 2026-12-09.
  [Approval review](https://github.com/warpdotdev-demos/linkding/pull/56#pullrequestreview-6254967143).

## Product behavior

1. In a selected bundle, show a secondary button labeled **Search all bookmarks**
   beside the search input. Keep it visible without opening a menu on desktop
   and mobile; allow it to wrap below the input on narrow screens.
2. Enter in the input keeps the existing bundle-scoped submission. Preserve
   autocomplete's existing Enter/Tab behavior when a suggestion is selected.
   The new button supports Tab focus, Enter/Space activation, and touch.
   Do not add a shortcut or change an existing one.
3. Activating the button uses the current input text, including edits not yet
   submitted. Remove the bundle and all its conditions: saved terms, included
   tags, excluded tags, unread state, and sharing state.
4. Keep the query's terms, tags, and operators. Keep active non-bundle parameters
   `user`, `sort`, `shared`, `unread`, `modified_since`, and `added_since`,
   including saved search preferences. A retained `user` parameter must not
   widen the existing owned-bookmarks authorization boundary.
   “All” removes bundle constraints, not these independent filters.
5. Show only the current user's non-archived bookmarks. Exclude archived
   bookmarks and other users' bookmarks, including their shared bookmarks.
6. Use the ordinary **Bookmarks** results view with no selected bundle and no
   special Return control. Start on page 1. Keep the existing empty-result and
   invalid-query presentation; do not silently fall back to another scope.
7. Keep the new search in browser history. Back immediately after the action
   returns to the preceding bundle URL and its submitted state. Reload and a
   copied results URL retain the unbundled query and filters. Clearing the
   input and submitting stays unbundled. Selecting a bundle again uses normal
   bundle navigation; do not store a persistent global-search mode.
8. Leave autocomplete unchanged. Bookmark suggestions can cross bundle
   boundaries; selecting one opens its URL using the configured link target.
   Do not turn selection into a results-page search. Keep tag suggestions and
   recent-search behavior unchanged.

## Technical design

- `bookmarks/templates/bookmarks/search.html:3-14` submits GET with hidden
  bundle state from `bookmarks/forms.py:300-311`.
  `bookmarks/queries.py:227-305` intersects query and bundle conditions.
- Add a secondary submit button after the existing default submit control:
  `name="search_all"`, `value="1"`. Render it when `search.bundle` exists and
  mode is the normal owned-bookmarks mode. Preserve implicit Enter submission.
- In `bookmarks/views/bookmarks.py:index:43`, handle that intent before result
  contexts. Copy GET parameters, remove `bundle`, and call
  `BookmarkSearch.from_request` with existing profile search preferences
  (`bookmarks/models.py:329-343`).
- Redirect to `reverse("linkding:bookmarks.index")` with URL-encoded
  `search.query_params`. This excludes intent, `page`, `details`, and return
  context. Use normal GET history, not replacement or a profile write.
- Reuse `ActiveBookmarksContext` (`bookmarks/views/contexts.py:82-94`) and
  `query_bookmarks` (`bookmarks/queries.py:33-38`). Keep autocomplete
  (`bookmarks/frontend/components/search-autocomplete.js:182-230`) unchanged.
  Follow existing button styles and responsive search-container rules.

## Decisions

| Choice | Alternative and trade-off | Reason for chosen option |
| --- | --- | --- |
| Separate action | A Bundle/All selector makes scope explicit but adds a mode to manage. | Preserve familiar Enter behavior and offer one explicit escape action. |
| Normal unbundled results | Retaining bundle context enables a Return control but adds navigation state. | Reuse normal URLs and browser Back; no new return state. |
| Preserve independent filters | Resetting them broadens matches but discards deliberate restrictions. | Escape only the bundle; preserve the user's other search choices. |
| Own, non-archived scope | Including archive or others' shared items finds more but changes existing scope and access expectations. | Match the normal Bookmarks view. |
| Unchanged autocomplete | Scope-matched suggestions reduce the existing mismatch but expand this change. | Preserve direct bookmark navigation; do not add separate autocomplete work. |

## Assumptions

- **A1:** Show the new action only in normal owned-bookmark bundle views.
  Leave archive and shared-view controls unchanged.
- **A2:** An empty query opens the ordinary unbundled listing with retained
  filters on page 1; it does not require a validation error.

## Out of scope

- A default-bundle setting, a persistent scope preference, or a new shortcut.
- Archive/shared redesign, autocomplete fixes, parser changes, new API
  endpoints, models/migrations, and unrelated filter or navigation changes.

## Validation criteria

Required for implementation of the approved spec.

- Extend `bookmarks/tests/test_bookmark_index_view.py` and
  `bookmarks/tests/test_bookmark_search_form.py`; run `make test`, which also
  includes search-model and query regressions. Check control visibility, normal
  bundle intersection, canonical redirect, all retained parameters, and no
  profile writes. Include every bundle condition in behavior 3, conflicting
  independent filters, saved preferences, URL-sensitive query text, tags/operators,
  empty/invalid queries, archived matches, and another user's shared matches.
- Run `make lint` and `npm run build`.
- After a successful build, use computer use on the real app with matching
  bookmarks inside/outside a bundle. Check behaviors 1-8: ordinary Enter,
  Tab/Enter/Space activation, touch at 375px width, retained filters, reload,
  copied URL, clear-and-submit, immediate Back, and autocomplete direct opening.
  Check light/dark focus styling and no mobile overflow.
- Capture a computer-use **video** of scoped search, the action finding the
  outside match, reload, and Back. Capture a **screenshot** of the mobile
  control. Put proof in the PR description, video above screenshots.
