---
layout: index
title: By Date
deck: Posts by month, newest first.
permalink: /dates/
content-type: eg
---

<div class="np-index-body-inner">
{% assign postsByMonth = site.posts | group_by_exp: "post", "post.date | date: '%B %Y'" %}
{% for month in postsByMonth %}
<section class="np-ledger">
    <h3 class="np-section-title" id="{{ month.name | slugify }}">{{ month.name }}</h3>
    <ul class="np-ledger-list">
    {% for post in month.items %}
        <li>
            <a class="np-lg-title" href="{{ post.url }}">{{ post.title }}</a>
            <span class="np-lg-meta">{{ post.date | date: "%b %-d" }} &middot; {% include np-category.html post=post %}</span>
        </li>
    {% endfor %}
    </ul>
</section>
{% endfor %}
</div>
