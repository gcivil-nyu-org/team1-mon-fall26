"""Community forum, laid out as in Kat's 11/12 Figma: the Forum page lists
recent posts on the left and shows the selected post with its comments on
the right.

#68 Browse Forum Posts: recent posts, filtered by topic, and the whole post.
#67 Create Forum Post: a form that publishes a post to the forum.
#69 Comment on Forum Posts: comments under the selected post.
#102 Remove Inappropriate Forum Content: admins open the forum from
Explore and remove a post or comment, after a confirm popup (Kat's Figma
"Remove Inappropriate Forum Content"). It's hidden from everyone.
#103 Restrict Forum Posting: an account an admin restricted can still read
the forum, but can't write posts or comments (Figma "Restricted User").
#104 Pin Helpful Forum Posts: admins pin a post so it shows under "Pinned" at
the top of the forum for everyone, and unpin it again (Kat's Figma "Pin
Helpful Forum Posts" and "Unpin Forum Posts").
#304 Edit or delete your own post or comment: the "…" menu on your own post
or comment (Kat's Figma "PawPal - Forum (Continued)"). A post is edited in a
popup and a comment in place; deleting asks first, then it's gone for everyone."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.restriction import is_forum_restricted
from staff.accounts import can_restrict
from staff.views import staff_required

from .authors import describe, initials, theme
from .forms import CommentForm, PostForm
from .models import Comment, GuidelineRule, Post, guidelines_updated_at

PER_PAGE = 20
AUTHOR = ("author", "author__account_profile", "author__caregiver_profile")
# #102: comments users can see, for the comment counts.
VISIBLE_COMMENTS = Count("comments", filter=Q(comments__removed_at__isnull=True))
# After removing, the Forum page shows a banner (?done=).
REMOVED = {"post_removed": "Post", "comment_removed": "Comment"}
# #104: the banner after pinning or unpinning, with the Figma's wording.
PIN_DONE = {
    "pinned": "Post pinned. It now shows at the top of the forum.",
    "unpinned": "Post unpinned. It no longer shows at the top of the forum.",
}
# #304: the banner after editing (green) or deleting (red) your own post or
# comment, with the Figma's wording.
EDIT_DONE = {
    "post_updated": "Post updated! Others can now see your changes.",
    "comment_updated": "Comment updated! Others can now see your changes.",
}
DELETE_DONE = {
    "post_deleted": "Post deleted. It\u2019s been removed for everyone.",
    "comment_deleted": "Comment deleted. It\u2019s been removed from this post.",
}
# #304: the edit forms get their own field ids, apart from the comment box
# and the New post popup on the same page.
EDIT = "edit"


def _posts():
    """Posts that are still up: removed ones (#102) are hidden from everyone."""
    return Post.objects.visible().select_related(*AUTHOR)


def post_url(post):
    """The Forum page with this post open."""
    return f"{reverse('forum:list')}?post={post.pk}"


POSTED = "forum_just_posted"


def _forum(
    request,
    selected=None,
    form=None,
    post_form=None,
    edit_post_form=None,
    edit_comment_form=None,
):
    topic = request.GET.get("topic", "")
    if topic not in Post.Topic.values:
        topic = ""
    # Meta.ordering isn't used once posts are grouped to count comments.
    admin = request.user.is_staff
    posts = _posts().annotate(comment_count=VISIBLE_COMMENTS)
    if topic:
        posts = posts.filter(topic=topic)
    # #104: pinned posts sit above the recent ones, on the first page.
    page = Paginator(
        posts.unpinned().order_by("-created_at", "-pk"), PER_PAGE
    ).get_page(request.GET.get("page"))
    pinned = list(posts.pinned()) if page.number == 1 else []
    for post in [*pinned, *page]:
        describe(post)

    if selected is None:
        wanted = request.GET.get("post", "")
        if wanted.isdigit():
            selected = _posts().filter(pk=wanted).first()
        if selected is None:
            shown = [*pinned, *page.object_list]
            selected = shown[0] if shown else None

    comments = []
    if selected is not None:
        describe(selected)
        comments = [
            describe(comment)
            for comment in selected.comments.visible().select_related(*AUTHOR)
        ]

    # #304: what the author opened from the "…" menu of their own post or
    # comment: the Edit post popup, a comment being edited in place, or the
    # popup asking before deleting.
    mine = {
        "post": selected is not None and selected.author_id == request.user.pk,
        "comment": [c for c in comments if c.author_id == request.user.pk],
    }
    can_post = not is_forum_restricted(request.user)
    if not admin and edit_post_form is None and can_post and mine["post"]:
        if _asked(request, "edit_post", [selected]):
            edit_post_form = PostForm(instance=selected, prefix=EDIT)
    if edit_comment_form is None and not admin and can_post:
        editing = _asked(request, "edit_comment", mine["comment"])
        if editing is not None:
            edit_comment_form = CommentForm(instance=editing, prefix=EDIT)
    delete_post = (
        None
        if admin or not mine["post"]
        else _asked(request, "delete_post", [selected])
    )
    delete_comment = (
        None if admin else _asked(request, "delete_comment", mine["comment"])
    )

    new_comment = request.GET.get("new_comment", "")
    # Right after publishing: the "Posted!" banner and a NEW badge.
    just_posted = request.session.pop(POSTED, None)
    topics = [{"value": "", "label": "All", "active": not topic}] + [
        {"value": value, "label": label, "active": value == topic}
        for value, label in Post.Topic.choices
    ]
    return render(
        request,
        "forum/forum.html",
        {
            "page": page,
            "pinned": pinned,
            "topic": topic,
            "topics": topics,
            "selected": selected,
            "comments": comments,
            "form": form or CommentForm(),
            "new_comment": int(new_comment) if new_comment.isdigit() else None,
            "my_initials": initials(request.user),
            "my_theme": theme(request.user),
            "just_posted": just_posted,
            "post_form": post_form,
            # Admins look after the forum from Explore (Figma "Monitor Forum
            # Activity"): they don't write posts or comments there.
            "admin": admin,
            # #103: no New post or comment box for a restricted account.
            "can_post": can_post,
            # #304: your own post and comments get the "…" menu.
            "owns_post": not admin and mine["post"],
            "edit_post_form": edit_post_form,
            "edit_comment_form": edit_comment_form,
            "editing_comment": (
                edit_comment_form.instance.pk if edit_comment_form else None
            ),
            "delete_post": delete_post,
            "delete_comment": delete_comment,
            "edit_done": EDIT_DONE.get(request.GET.get("done")) if not admin else None,
            "delete_done": (
                DELETE_DONE.get(request.GET.get("done")) if not admin else None
            ),
            # #103: admins can restrict the author's forum posting.
            "can_restrict_author": admin
            and selected is not None
            and can_restrict(request.user, selected.author)
            and not is_forum_restricted(selected.author),
            # #102: Remove asks for confirmation in a popup first.
            "confirm_post": admin and _to_confirm(request, "remove_post", selected),
            "confirm_comment": admin
            and _to_confirm(request, "remove_comment", selected, comments),
            "removed": REMOVED.get(request.GET.get("done")) if admin else None,
            "pin_done": PIN_DONE.get(request.GET.get("done")) if admin else None,
            # #105: everyone else reads the community guidelines in a popup
            # (Kat's Figma "Community Guidelines (User)"); admins edit them
            # on their own page.
            **_guidelines_popup(request, admin),
        },
    )


def _guidelines_popup(request, admin):
    if admin or request.GET.get("guidelines") != "1":
        return {}
    return {
        "guidelines": list(GuidelineRule.objects.shown()),
        "guidelines_updated_at": guidelines_updated_at(),
    }


def _asked(request, key, items):
    """The item (of the person's own) whose ?key=<pk> is in the address."""
    pk = request.GET.get(key, "")
    if not pk.isdigit():
        return None
    return next((item for item in items if item.pk == int(pk)), None)


def _to_confirm(request, key, selected, comments=()):
    """The post (or one of its comments) the Remove popup is about."""
    pk = request.GET.get(key, "")
    if selected is None or not pk.isdigit():
        return None
    items = comments if key == "remove_comment" else [selected]
    return next((item for item in items if item.pk == int(pk)), None)


@login_required
def post_list(request):
    return _forum(request)


@login_required
def post_detail(request, pk):
    """Old links to a post open it on the Forum page."""
    return redirect(post_url(get_object_or_404(_posts(), pk=pk)))


@require_POST
@login_required
def add_comment(request, pk):
    # No new comments on a removed post (#102).
    post = get_object_or_404(_posts(), pk=pk)
    if is_forum_restricted(request.user):
        # #103: the Forum page says why there's no comment box.
        return redirect(post_url(post))
    form = CommentForm(request.POST)
    if not form.is_valid():
        return _forum(request, selected=post, form=form)
    comment = form.save(commit=False)
    comment.post = post
    comment.author = request.user
    comment.save()
    # The new comment is highlighted, as in the "Comment posted" frame.
    return redirect(f"{post_url(post)}&new_comment={comment.pk}#comment-{comment.pk}")


@login_required
def post_create(request):
    """The "New post" popup over the Forum page (Figma "Create Forum Post")."""
    if is_forum_restricted(request.user):
        # #103: the Forum page says why New post is greyed out.
        return redirect("forum:list")
    form = PostForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        request.session[POSTED] = post.pk
        return redirect(post_url(post))
    return _forum(request, post_form=form)


def _remove(item):
    if item.removed_at is None:
        item.removed_at = timezone.now()
        item.save(update_fields=["removed_at"])


@require_POST
@staff_required
def remove_post(request, pk):
    """#102: an admin removes a spam or abusive post. No one sees it (or its
    comments) anymore, so the Forum page opens on the newest post."""
    post = get_object_or_404(Post, pk=pk)
    _remove(post)
    return redirect(f"{reverse('forum:list')}?done=post_removed")


@require_POST
@staff_required
def remove_comment(request, pk):
    """#102: an admin removes a spam or abusive comment."""
    comment = get_object_or_404(Comment.objects.select_related("post"), pk=pk)
    _remove(comment)
    return redirect(f"{post_url(comment.post)}&done=comment_removed")


@require_POST
@staff_required
def pin_post(request, pk):
    """#104: an admin pins a helpful post to the top of the forum. Only posts
    still up can be pinned: removed ones (#102) give Not found."""
    post = get_object_or_404(_posts(), pk=pk)
    if post.pinned_at is None:
        post.pinned_at = timezone.now()
        post.pinned_by = request.user
        post.save(update_fields=["pinned_at", "pinned_by"])
    return redirect(f"{post_url(post)}&done=pinned")


@require_POST
@staff_required
def unpin_post(request, pk):
    """#104: the post goes back among the recent posts."""
    post = get_object_or_404(Post, pk=pk)
    if post.pinned_at is not None:
        post.pinned_at = None
        post.pinned_by = None
        post.save(update_fields=["pinned_at", "pinned_by"])
    return redirect(f"{post_url(post)}&done=unpinned")


def _own_post(request, pk):
    """#304: only the author can change or delete their post. For anyone
    else it isn't there (Not found)."""
    return get_object_or_404(_posts(), pk=pk, author=request.user)


def _own_comment(request, pk):
    return get_object_or_404(
        Comment.objects.visible().select_related("post"),
        pk=pk,
        author=request.user,
        post__removed_at__isnull=True,
    )


@require_POST
@login_required
def edit_post(request, pk):
    """#304: the author saves the Edit post popup (Figma "Edit Post")."""
    post = _own_post(request, pk)
    if is_forum_restricted(request.user):
        # #103: a restricted account can't write in the forum.
        return redirect(post_url(post))
    form = PostForm(request.POST, instance=post, prefix=EDIT)
    if not form.is_valid():
        return _forum(request, selected=post, edit_post_form=form)
    if form.has_changed():
        post = form.save(commit=False)
        post.edited_at = timezone.now()
        post.save(update_fields=["title", "topic", "body", "edited_at"])
    return redirect(f"{post_url(post)}&done=post_updated")


@require_POST
@login_required
def delete_post(request, pk):
    """#304: the author deletes their post, and its comments, for everyone
    (Figma "Delete Post Confirmation")."""
    _own_post(request, pk).delete()
    return redirect(f"{reverse('forum:list')}?done=post_deleted")


@require_POST
@login_required
def edit_comment(request, pk):
    """#304: the author saves their comment, edited in place (Figma "Edit
    Comment")."""
    comment = _own_comment(request, pk)
    post = comment.post
    if is_forum_restricted(request.user):
        return redirect(post_url(post))
    form = CommentForm(request.POST, instance=comment, prefix=EDIT)
    if not form.is_valid():
        return _forum(request, selected=post, edit_comment_form=form)
    if form.has_changed():
        comment = form.save(commit=False)
        comment.edited_at = timezone.now()
        comment.save(update_fields=["body", "edited_at"])
    return redirect(f"{post_url(post)}&done=comment_updated#comment-{comment.pk}")


@require_POST
@login_required
def delete_comment(request, pk):
    """#304: the author deletes their comment (Figma "Delete Comment
    Confirmation")."""
    comment = _own_comment(request, pk)
    post = comment.post
    comment.delete()
    return redirect(f"{post_url(post)}&done=comment_deleted#comments")
