---
layout: index
permalink: /archive
title: Archive
deck: Every post, newest first.
---

<div class="np-index-body-inner">
<section class="np-ledger">
    <h3 class="np-section-title">Posts</h3>
    <ul class="np-ledger-list">
    {% for item in site.posts %}
        <li>
            <a class="np-lg-title" href="{{ item.url }}">{{ item.title }}</a>
            <span class="np-lg-meta">{{ item.date | date: "%b %-d, %Y" }}</span>
        </li>
    {% endfor %}
    </ul>
</section>

<h3 class="np-section-title">Tags</h3>
<div class="np-subject-index">
    {% assign tags = site.tags | sort %}
    {% for tag in tags %}
    <section class="np-subject">
        <h3 class="np-subject-head" id="{{ tag | first | slugify }}">
            <a href="/tags/{{ tag | first | slugify }}">{{ tag | first }}</a>
            <span class="np-subject-count">{{ tag | last | size }}</span>
        </h3>
        <ul class="np-subject-list">
            {% for post in tag.last %}
            <li><a href="{{ post.url }}">{{ post.title }}</a></li>
            {% endfor %}
        </ul>
    </section>
    {% endfor %}
</div>
</div>
