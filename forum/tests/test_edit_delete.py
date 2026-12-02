"""#304 Edit or delete your own forum posts and comments, as in Kat's Figma
"Forum (Continued)": the author's "…" menu has Edit and Delete. Edits show
"Edited", deleting asks first, and a banner says what happened. Nobody
else can change or delete them."""

from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.restriction import restrict_forum
from forum.models import Comment, Post

from .test_browse import LIST_URL, ForumTestData, detail_url

User = get_user_model()


def edit_post_url(post):
    return reverse("forum:edit_post", args=[post.pk])


def delete_post_url(post):
    return reverse("forum:delete_post", args=[post.pk])


def edit_comment_url(comment):
    return reverse("forum:edit_comment", args=[comment.pk])


def delete_comment_url(comment):
    return reverse("forum:delete_comment", args=[comment.pk])


class EditDeleteTestData(ForumTestData):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # Kat (owner) wrote cls.newer; Chloe (sitter) wrote cls.older.
        cls.mine = Comment.objects.create(
            post=cls.older, author=cls.owner, body="Try Hillside Dog Park!"
        )
        cls.theirs = Comment.objects.create(
            post=cls.older, author=cls.sitter, body="Thanks!"
        )

    def edit_post(self, post, **changes):
        data = {"title": post.title, "topic": post.topic, "body": post.body}
        data.update(changes)
        return self.client.post(
            edit_post_url(post), {f"edit-{k}": v for k, v in data.items()}
        )


class MenuTests(EditDeleteTestData):
    def test_your_post_has_edit_and_delete(self):
        response = self.client.get(detail_url(self.newer))
        self.assertContains(response, "forum-more-post")
        self.assertContains(
            response, f"?post={self.newer.pk}&amp;edit_post={self.newer.pk}"
        )
        self.assertContains(
            response, f"?post={self.newer.pk}&amp;delete_post={self.newer.pk}"
        )

    def test_no_menu_on_someone_elses_post(self):
        response = self.client.get(detail_url(self.older))
        self.assertNotContains(response, "forum-more-post")

    def test_only_your_comment_has_a_menu(self):
        response = self.client.get(detail_url(self.older))
        self.assertContains(response, "forum-more-comment", count=1)
        self.assertContains(response, f"edit_comment={self.mine.pk}")
        self.assertNotContains(response, f"edit_comment={self.theirs.pk}")
        self.assertContains(
            response, f'class="forum-comment is-mine" id="comment-{self.mine.pk}"'
        )

    def test_admins_get_no_author_menus(self):
        admin = User.objects.create_user("ada", password="pw-12345!", is_staff=True)
        Post.objects.create(author=admin, title="Admin note", body="Hi", topic="tips")
        self.client.force_login(admin)
        response = self.client.get(detail_url(self.older))
        self.assertNotContains(response, "forum-more-comment")
        self.assertNotContains(response, "forum-more-post")

    def test_restricted_users_can_delete_but_not_edit(self):
        restrict_forum(self.owner)
        response = self.client.get(detail_url(self.newer))
        self.assertContains(response, "Delete post")
        self.assertNotContains(response, "Edit post")


class EditPostTests(EditDeleteTestData):
    def test_popup_opens_with_the_post_filled_in(self):
        response = self.client.get(
            f"{detail_url(self.newer)}&edit_post={self.newer.pk}"
        )
        self.assertContains(response, "forum-edit-popup")
        self.assertContains(response, 'value="Best cafes for dogs"')
        self.assertContains(
            response, 'value="places" id="id_edit-topic_0" required checked'
        )

    def test_no_popup_for_someone_elses_post(self):
        response = self.client.get(
            f"{detail_url(self.older)}&edit_post={self.older.pk}"
        )
        self.assertNotContains(response, "forum-edit-popup")

    def test_save_changes_the_post(self):
        response = self.edit_post(self.newer, title="Best dog cafes", topic="tips")
        self.assertRedirects(response, f"{detail_url(self.newer)}&done=post_updated")
        self.newer.refresh_from_db()
        self.assertEqual(self.newer.title, "Best dog cafes")
        self.assertEqual(self.newer.topic, "tips")
        self.assertIsNotNone(self.newer.edited_at)

        page = self.client.get(response.url)
        self.assertContains(page, "Post updated! Others can now see your changes.")
        self.assertContains(page, "· Edited")

    def test_saving_without_changes_isnt_an_edit(self):
        self.edit_post(self.newer)
        self.newer.refresh_from_db()
        self.assertIsNone(self.newer.edited_at)

    def test_empty_title_shows_the_popup_again(self):
        response = self.edit_post(self.newer, title="")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "forum-edit-popup")
        self.assertContains(response, "Almost there.")
        self.newer.refresh_from_db()
        self.assertEqual(self.newer.title, "Best cafes for dogs")

    def test_cant_edit_someone_elses_post(self):
        response = self.edit_post(self.older, title="Hacked")
        self.assertEqual(response.status_code, 404)
        self.older.refresh_from_db()
        self.assertEqual(self.older.title, "Quiet dog runs?")

    def test_restricted_users_cant_edit(self):
        restrict_forum(self.owner)
        response = self.edit_post(self.newer, title="Changed")
        self.assertRedirects(response, detail_url(self.newer))
        self.newer.refresh_from_db()
        self.assertEqual(self.newer.title, "Best cafes for dogs")

    def test_edit_needs_post(self):
        response = self.client.get(edit_post_url(self.newer))
        self.assertEqual(response.status_code, 405)


class DeletePostTests(EditDeleteTestData):
    def test_confirm_popup(self):
        response = self.client.get(
            f"{detail_url(self.newer)}&delete_post={self.newer.pk}"
        )
        self.assertContains(response, "Delete your post?")
        self.assertContains(response, "This can’t be undone.")
        self.assertContains(response, f'action="{delete_post_url(self.newer)}"')

    def test_delete_removes_it_for_everyone(self):
        Comment.objects.create(post=self.newer, author=self.sitter, body="Nice")
        response = self.client.post(delete_post_url(self.newer))
        self.assertRedirects(response, f"{LIST_URL}?done=post_deleted")
        self.assertFalse(Post.objects.filter(pk=self.newer.pk).exists())
        self.assertFalse(Comment.objects.filter(body="Nice").exists())

        page = self.client.get(response.url)
        self.assertContains(page, "Post deleted. It’s been removed for everyone.")
        self.assertNotContains(page, "Best cafes for dogs")

    def test_cant_delete_someone_elses_post(self):
        response = self.client.post(delete_post_url(self.older))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Post.objects.filter(pk=self.older.pk).exists())

    def test_restricted_users_can_delete(self):
        restrict_forum(self.owner)
        self.client.post(delete_post_url(self.newer))
        self.assertFalse(Post.objects.filter(pk=self.newer.pk).exists())


class EditCommentTests(EditDeleteTestData):
    def test_edit_opens_in_place(self):
        response = self.client.get(
            f"{detail_url(self.older)}&edit_comment={self.mine.pk}"
        )
        self.assertContains(response, "forum-comment is-mine is-editing")
        self.assertContains(response, 'value="Try Hillside Dog Park!"')

    def test_save_changes_the_comment(self):
        response = self.client.post(
            edit_comment_url(self.mine), {"edit-body": "Try Prospect Park!"}
        )
        self.assertRedirects(
            response,
            f"{detail_url(self.older)}&done=comment_updated#comment-{self.mine.pk}",
            fetch_redirect_response=False,
        )
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.body, "Try Prospect Park!")
        self.assertIsNotNone(self.mine.edited_at)

        page = self.client.get(f"{detail_url(self.older)}&done=comment_updated")
        self.assertContains(page, "Comment updated! Others can now see your changes.")
        self.assertContains(page, "· Edited")

    def test_empty_comment_stays_in_edit(self):
        response = self.client.post(edit_comment_url(self.mine), {"edit-body": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is-editing")
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.body, "Try Hillside Dog Park!")

    def test_cant_edit_someone_elses_comment(self):
        response = self.client.post(
            edit_comment_url(self.theirs), {"edit-body": "Hacked"}
        )
        self.assertEqual(response.status_code, 404)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.body, "Thanks!")

    def test_saving_without_changes_isnt_an_edit(self):
        self.client.post(
            edit_comment_url(self.mine), {"edit-body": "Try Hillside Dog Park!"}
        )
        self.mine.refresh_from_db()
        self.assertIsNone(self.mine.edited_at)

    def test_restricted_users_cant_edit(self):
        restrict_forum(self.owner)
        response = self.client.post(
            edit_comment_url(self.mine), {"edit-body": "Changed"}
        )
        self.assertRedirects(response, detail_url(self.older))
        self.mine.refresh_from_db()
        self.assertEqual(self.mine.body, "Try Hillside Dog Park!")


class DeleteCommentTests(EditDeleteTestData):
    def test_confirm_popup(self):
        response = self.client.get(
            f"{detail_url(self.older)}&delete_comment={self.mine.pk}"
        )
        self.assertContains(response, "Delete your comment?")
        self.assertContains(response, f'action="{delete_comment_url(self.mine)}"')

    def test_delete_removes_it(self):
        response = self.client.post(delete_comment_url(self.mine))
        self.assertRedirects(
            response,
            f"{detail_url(self.older)}&done=comment_deleted#comments",
            fetch_redirect_response=False,
        )
        self.assertFalse(Comment.objects.filter(pk=self.mine.pk).exists())
        page = self.client.get(f"{detail_url(self.older)}&done=comment_deleted")
        self.assertContains(page, "Comment deleted. It’s been removed from this post.")
        self.assertNotContains(page, "Try Hillside Dog Park!")

    def test_cant_delete_someone_elses_comment(self):
        response = self.client.post(delete_comment_url(self.theirs))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Comment.objects.filter(pk=self.theirs.pk).exists())
