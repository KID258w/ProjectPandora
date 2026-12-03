from rest_framework import serializers


class TagBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    color = serializers.CharField()


class AuthorBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()


class LogListSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    author_id = serializers.IntegerField()
    author_name = serializers.CharField()
    log_date = serializers.DateField()
    status = serializers.CharField()
    completed_work = serializers.CharField()
    next_day_plan = serializers.CharField()
    submitted_at = serializers.DateTimeField(allow_null=True)
    updated_at = serializers.DateTimeField()


class LogDetailSerializer(LogListSerializer):
    author = AuthorBriefSerializer()
    department_id = serializers.IntegerField(allow_null=True)
    team_id = serializers.IntegerField(allow_null=True)
    created_at = serializers.DateTimeField()
    tags = TagBriefSerializer(many=True)


class LogSavedSerializer(LogDetailSerializer):
    can_edit = serializers.BooleanField()


class LogMineSerializer(serializers.Serializer):
    log_date = serializers.DateField()
    log = LogDetailSerializer(allow_null=True)
    status = serializers.CharField()
    can_edit = serializers.BooleanField()


class CalendarDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    has_submitted_log = serializers.BooleanField()


class LogCalendarSerializer(serializers.Serializer):
    year = serializers.IntegerField()
    month = serializers.IntegerField()
    days = CalendarDaySerializer(many=True)


class LogViewerSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()
    business_role = serializers.CharField()
    department_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)


class LogCommentAuthorSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    display_name = serializers.CharField()
    business_role = serializers.CharField()
    department_name = serializers.CharField(allow_null=True)
    team_name = serializers.CharField(allow_null=True)


class LogCommentReplyTargetSerializer(serializers.Serializer):
    id = serializers.IntegerField(help_text="被回复评论或回复的 ID。")
    display_name = serializers.CharField(help_text="回复目标作者当前显示名。")
    is_deleted = serializers.BooleanField(help_text="回复目标是否已软删除。")


class LogCommentSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    content = serializers.CharField(allow_null=True, help_text="评论正文；已删除时为 null。")
    reply_to = LogCommentReplyTargetSerializer(allow_null=True, help_text="回复目标；主评论为 null。")
    is_deleted = serializers.BooleanField(help_text="是否为已删除占位。")
    can_delete = serializers.BooleanField(help_text="当前登录用户是否可以删除这条未删除评论。")
    author = LogCommentAuthorSerializer()
    is_log_author = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class LogCommentPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = LogCommentSerializer(many=True)


class LogCommentDeleteSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    is_deleted = serializers.BooleanField()
