---
layout: post
title: "ClickHouse Internals"
description: "ClickHouse internals: table definition, inserts, durability, merges, storage, query execution, and updates, using one example table."
date: 2026-11-04
tags:
  - Internals
  - Databases
  - Distributed Systems
author: Adesh Nalpet Adimurthy
highlight: green
deck: "Table definition, inserts, durability, merges, storage, query execution and updates, using one example table."
side_panel_first: true
---

<p>ClickHouse is an open-source, column-oriented database for real-time analytics. Written in C++ and ships as a single binary. Queries run on a vectorized execution engine, and the <code>MergeTree</code> family of table engines is the main storage format.</p>

<p>ClickHouse started in 2009 at Yandex as a filter and aggregation operator for web-scale log data, the click records of the Yandex.Metrica web analytics service. It was later open-sourced in 2016.</p>

<h3>1. Core Concepts</h3>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-core-concepts.svg">

<h3>1.1. Overview</h3>

<p>ClickHouse runs on a single server or on a cluster with sharding, replication or both. Every server runs the same binary, with the same storage format and query engine. A cluster uses the <code>Distributed</code> table engine for sharding, the <code>ReplicatedMergeTree</code> engines for replication, and ClickHouse Keeper for coordination.</p>

<div class="np-note">
<p>ClickHouse Cloud replaces <code>ReplicatedMergeTree</code> with <code>SharedMergeTree</code>, a table engine family built on shared object storage.</p>
</div>

<h3>1.2. Server</h3>

<p>A client sends a query to a protocol handler, the query engine parses, analyzes and plans the query, then executes the plan. It reads and writes data through table engines, including integration engines for external systems such as S3, MySQL and Kafka. An async insert first waits in the async insert queue, which flushes many small inserts together as one.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-server-anatomy.svg">

<p>Background work runs on its own threads, apart from queries:</p>

<ul>
<li><p>A schedule pool runs small periodic jobs for each table: picking parts to merge, picking up new entries from the replication log, and deleting old parts.</p></li>
<li><p>Executors run the heavier work, merges and mutations, fetches of parts from other replicas, and moves between disks.</p></li>
<li><p>A common executor runs the rest of the replication work, such as dropping a partition.</p></li>
</ul>

<p>On a cluster, rows for other shards go out through the <code>Distributed</code> sender, which delivers them over native TCP. Replicas copy new parts from each other through the interserver endpoint on port <code>9009</code>. Replication and <code>ON CLUSTER</code> statements go through Keeper: the Keeper client holds each server's session with Keeper, and the DDL worker runs the <code>ON CLUSTER</code> statements from the queue in Keeper.</p>

<h3>1.3. Table Engines</h3>

<p>Every table has a table engine that decides how and where the data is stored, which queries the table supports, and whether it is replicated.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-engines.svg">

<div class="table-container">
<table>
  <thead>
    <tr><th>Family</th><th>Engines</th><th>Where the data lives</th></tr>
  </thead>
  <tbody>
    <tr><td><code>MergeTree</code></td><td><code>MergeTree</code>, <code>ReplacingMergeTree</code>, <code>SummingMergeTree</code>, <code>AggregatingMergeTree</code>, <code>CollapsingMergeTree</code>, <code>VersionedCollapsingMergeTree</code>, <code>GraphiteMergeTree</code>, <code>CoalescingMergeTree</code>, and their <code>Replicated</code> versions</td><td>Sorted parts on local disks or object storage, merged in the background. The example uses this family</td></tr>
    <tr><td>Log</td><td><code>TinyLog</code>, <code>StripeLog</code>, <code>Log</code></td><td>Files on disk. Writes append to the end. No indexes, no mutations. Meant for many small tables of up to about 1 million rows each, read whole</td></tr>
    <tr><td>Integration</td><td><code>S3</code>, <code>Kafka</code>, <code>MySQL</code>, <code>PostgreSQL</code> and others</td><td>In an external system, such as S3, Kafka or MySQL, or locally in another storage engine, such as RocksDB</td></tr>
    <tr><td>Special</td><td><code>Memory</code>, <code>Buffer</code>, <code>Distributed</code> and others</td><td>Depends on the engine</td></tr>
  </tbody>
</table>
</div>

<p>The special engines, by where their data lives:</p>

<div class="table-container table-container--scroll">
<table>
  <thead>
    <tr><th>Engine</th><th>Data</th><th>Behavior</th></tr>
  </thead>
  <tbody>
    <tr><td><code>Memory</code></td><td>RAM</td><td>Stores data uncompressed by default. The data is lost on restart</td></tr>
    <tr><td><code>Buffer</code></td><td>RAM, then another table</td><td>Buffers inserts and flushes them to another table when the elapsed time, rows and bytes all pass their minimum thresholds, or when any one of them passes its maximum threshold. Reads see both</td></tr>
    <tr><td><code>MaterializedView</code></td><td>Its target table</td><td>Runs its <code>SELECT</code> on rows inserted into its source table and writes the result to the target table. A refreshable view reruns it on a schedule instead</td></tr>
    <tr><td><code>Set</code></td><td>RAM, also written to disk</td><td>A data set for the right side of <code>IN</code></td></tr>
    <tr><td><code>Join</code></td><td>RAM, also written to disk</td><td>A prepared structure for the right side of <code>JOIN</code></td></tr>
    <tr><td><code>Dictionary</code></td><td>The dictionary, in RAM for most layouts</td><td>Shows a dictionary's data as a table</td></tr>
    <tr><td><code>Distributed</code></td><td>None. By default, pending inserts are queued on local disk</td><td>Sends queries and inserts to tables on the servers of a cluster</td></tr>
    <tr><td><code>Merge</code></td><td>None</td><td>Reads from any number of other tables at once</td></tr>
    <tr><td><code>View</code></td><td>None</td><td>Stores a <code>SELECT</code> query and runs it on read</td></tr>
    <tr><td><code>Alias</code></td><td>None</td><td>Forwards reads and writes to another table</td></tr>
    <tr><td><code>QueryRunner</code></td><td>None</td><td>Runs each inserted row as a query, locally or on a remote cluster</td></tr>
    <tr><td><code>Null</code></td><td>None</td><td>Discards writes. Reads return nothing</td></tr>
    <tr><td><code>File</code></td><td>A local file</td><td>Stores data in a supported format, such as <code>TabSeparated</code> or <code>Native</code></td></tr>
    <tr><td><code>FileLog</code></td><td>Log files</td><td>Reads application log files as a stream of records</td></tr>
    <tr><td><code>URL</code></td><td>A remote HTTP or HTTPS server</td><td>Reads and writes data there</td></tr>
    <tr><td><code>KeeperMap</code></td><td>Keeper</td><td>Key-value data with linearizable writes</td></tr>
    <tr><td><code>Executable</code></td><td>Generated</td><td>Rows come from a script that writes them to stdout</td></tr>
    <tr><td><code>GenerateRandom</code></td><td>Generated</td><td>Random data for a given schema</td></tr>
  </tbody>
</table>
</div>

<h3>1.4. Parts and Partitions</h3>

<p>A <code>MergeTree</code> table stores its rows in parts. A part is a directory holding some of the table's rows, sorted by the table's sorting key, which is set by <code>ORDER BY</code> clause. Parts are never modified once written: inserts and background merges write new parts, and the parts a merge combines are removed afterwards, the design itself is based on the log-structured merge tree (LSM tree).</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-lsm.svg">

<p><code>MergeTree</code> has no <code>memtable</code> and no <code>write-ahead-log</code> (unlike LSM). Rows reach disk only as parts, written by the insert itself or by a flush of the async insert queue.</p>

<p>A partition is the set of parts with the same value of the partition key, an expression set by the table's <code>PARTITION BY</code> clause. A part never holds rows of two partitions, and a merge combines parts of a single partition only. Partitions have no directory of their own: part directories sit side by side in the table's directory, and each part's name starts with its partition ID.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-sharded-replacing.svg">

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-part-name.svg">

<p>The partition ID comes from the partition-key value. For an integer, such as <code>202610</code> for October 2026, the ID is the number itself, and for a <code>Date</code> it is the date as <code>YYYYMMDD</code>. For other types, such as a string, it is a hash of the value. A table without a partition key has a single partition, with the ID <code>all</code>.</p>

<p>Each part written by an insert gets a new block number, used as both its min and max block. Block numbers are handed out in increasing order. A merged part takes the lowest min block and the highest max block of its source parts, so it covers the block numbers of all its sources. The level of a part written by an insert is 0, or 1 when the engine has already combined its rows at insert, as <code>ReplacingMergeTree</code> does by default, and a merged part's level is one higher than the highest level of its sources.</p>

<h3>1.5. Shards, Replicas and Keeper</h3>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-cluster-anatomy.svg">

<p>In a sharded cluster, a table's rows are divided between shards, each holding a different subset. Each shard has one or more replicas: servers that store the same rows. Every server has its own local table. A <code>Distributed</code> table reads from the local tables of all shards and sends each inserted row to one shard, chosen by a sharding key. It stores no rows of its own.</p>

<p>With a <code>Replicated</code> engine, such as <code>ReplicatedMergeTree</code>, the replicas of a shard keep the same parts of a table. Replication is per table, asynchronous, and has no primary: any replica accepts inserts, and the other replicas copy the new part. Each replica follows a shared log of changes, such as new parts and merges, stored in Keeper.</p>

<p>Keeper is a coordination service, compatible with ZooKeeper, used for replication and for <code>ON CLUSTER</code> statements, which run a statement on every server of a cluster. It uses the Raft consensus algorithm and runs as its own process or inside a ClickHouse server. Its state for a replicated table includes the replication log, each replica's list of parts, block numbers per partition, and hashes of recent inserts for deduplication. For <code>ON CLUSTER</code> statements, it stores a single queue that every server of the cluster reads.</p>

<h3>2. The Example</h3>

<h3>2.1. Table Definition</h3>

<p>Consider a table for page views, called <code>events</code>, with each row representing a view. Since storage depends on the table engine, some details change with the engine: all <code>MergeTree</code> engines write the same part format, but they differ in how rows with the same sorting-key are combined, and the <code>ReplacingMergeTree</code> table has one more column for it, <code>ver</code>.</p>

<div class="np-choice" data-choice="engine" data-carry>
  <p class="np-choice-label">Table engine</p>
  <div class="np-choice-options">
    <button class="black-button black-button--code" data-value="mergetree" aria-pressed="true">MergeTree</button>
    <button class="black-button black-button--code" data-value="replacing">ReplacingMergeTree</button>
  </div>
</div>

<div data-when="engine=mergetree">
<pre><code>CREATE TABLE events
(
    ts        DateTime,  -- time of the view
    site_id   UInt32,    -- site
    user_id   UInt64,    -- user
    url       String,    -- page URL
    duration  UInt32     -- time spent on the page
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(ts)
ORDER BY (site_id, ts);
</code></pre>
</div>

<div data-when="engine=replacing" hidden>
<pre><code>CREATE TABLE events
(
    ts        DateTime,  -- time of the view
    site_id   UInt32,    -- site
    user_id   UInt64,    -- user
    url       String,    -- page URL
    duration  UInt32,    -- time spent on the page
    ver       UInt32     -- version: the highest is kept
)
ENGINE = ReplacingMergeTree(ver)
PARTITION BY toYYYYMM(ts)
ORDER BY (site_id, ts);
</code></pre>
</div>

<div class="table-container">
<table>
  <thead>
    <tr><th>Clause</th><th>In <code>events</code></th><th>Effect</th></tr>
  </thead>
  <tbody>
    <tr><td><code>ORDER BY</code></td><td><code>(site_id, ts)</code></td><td>Rows in each part are sorted by site, then by time within a site</td></tr>
    <tr><td><code>PRIMARY KEY</code></td><td>not set</td><td>Same as <code>ORDER BY</code>. If set, it must be a prefix of <code>ORDER BY</code></td></tr>
    <tr><td><code>PARTITION BY</code></td><td><code>toYYYYMM(ts)</code></td><td>The rows of each month form one partition, such as <code>202610</code></td></tr>
  </tbody>
</table>
</div>

<h3>2.2. Deployment</h3>

<p>The example runs on one of three deployments: a single server, a replicated cluster, or a sharded + replicated cluster.</p>

<div class="np-choice" data-choice="deployment" data-carry>
  <p class="np-choice-label">Deployment</p>
  <div class="np-choice-options">
    <button class="black-button" data-value="single" aria-pressed="true">Single server</button>
    <button class="black-button" data-value="replicated">Replicated</button>
    <button class="black-button" data-value="sharded">Sharded + replicated</button>
  </div>
</div>

<div data-when="deployment=single">
<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-deployment-single.svg">
</div>

<div data-when="deployment=replicated" hidden>
<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-deployment-replicated.svg">
</div>

<div data-when="deployment=sharded" hidden>
<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-deployment-sharded.svg">
</div>

<p data-when="deployment=single">On a single server, <code>events</code> is a local table and Keeper is not used. The server reloads its definition from disk at startup.</p>

<div data-when="deployment=replicated|sharded" hidden>
<p><code>ON CLUSTER</code> queues the statement in Keeper. The DDL worker of every server runs it and fills in <code>{shard}</code> and <code>{replica}</code> from the server's own configuration, which creates its local <code>events</code> and adds it to its shard's replicas in Keeper. Replicas of a shard share one replication-log and copy each other's parts. All servers need and use the same definition of the <code>main</code> cluster.</p>

<pre><code>CREATE TABLE events ON CLUSTER main
(
    ...                -- columns as above
)
ENGINE = <span data-when="engine=mergetree">ReplicatedMergeTree('/clickhouse/tables/{shard}/events', '{replica}')</span><span data-when="engine=replacing" hidden>ReplicatedReplacingMergeTree('/clickhouse/tables/{shard}/events', '{replica}', ver)</span>
PARTITION BY toYYYYMM(ts)
ORDER BY (site_id, ts);
</code></pre>
</div>

<div data-when="deployment=sharded" hidden>
<p>Note, each shard has its own replication log, so shards never exchange parts. Inserts and queries go through <code>events_distributed</code>, a <code>Distributed</code> table that stores no rows and forwards both to the local <code>events</code> table of each shard. It sends each row to the shard chosen by <code>site_id</code>. With <code>internal_replication</code> set in the cluster definition, as in <code>main</code>, the row goes to one replica and replication copies it to the other. Otherwise <code>events_distributed</code> writes it to every replica.</p>

<pre><code>CREATE TABLE events_distributed ON CLUSTER main AS events
ENGINE = Distributed(main, default, events, site_id);
</code></pre>
</div>


<h3>3. Insert</h3>

<h3>3.1. Client to Server</h3>

<p>Consider an insert of three page views, two in October and one in November<span data-when="deployment!=single" hidden>, sent to <code>s1-r1</code></span>:</p>

<pre><code>INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES
    ('2026-10-14 09:00:00', 42, 1001, '/pricing', 30<span data-when="engine=replacing" hidden>, 1</span>),
    ('2026-10-14 09:05:00', 7,  1002, '/docs',    12<span data-when="engine=replacing" hidden>, 1</span>),
    ('2026-11-02 10:00:00', 42, 1003, '/blog',    45<span data-when="engine=replacing" hidden>, 1</span>);
</code></pre>

<p>The server writes rows in blocks, batches of rows held in memory column by column. Every block becomes at least one part on disk, and every part is a directory of files that a merge has to rewrite later. A client that writes one row at a time would create a part per row. ClickHouse has two insert modes, and async mode avoids this.</p>

<div class="np-choice" data-choice="insert" data-carry>
  <p class="np-choice-label">Insert mode</p>
  <div class="np-choice-options">
    <button class="black-button" data-value="async" aria-pressed="true">Async</button>
    <button class="black-button" data-value="sync">Sync</button>
  </div>
</div>

<div data-when="insert=async">
<p>In async mode, the default:</p>

<ul>
<li><p>The client sends the <code>INSERT</code> with its rows. The protocol handler does not parse text rows yet. It adds them to the async insert queue, in a buffer shared by every insert with the same query text, user, roles and settings.</p></li>
<li><p>The buffer is flushed when it holds 10 MiB of data or 450 inserts (by default), or when a timeout of 50 to 200 milliseconds runs out. The timeout grows while each insert arrives within 50 milliseconds of the previous one, so a table with frequent inserts collects more rows per flush.</p></li>
<li><p>On flush, a thread of the async insert queue parses all the buffered rows into one block and writes it.</p></li>
<li><p>By default, each client is acknowledged only after the flush has written its rows.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-async.svg">

<p>The result: at a thousand small inserts per second with the same query text, each insert arrives within 50 milliseconds of the previous one, so the timeout grows to 200 milliseconds. Each flush then holds 200 inserts, and the table gets five parts per second for each partition the rows touch, instead of a thousand. The tradeoff is latency, because an insert waits for the flush. An insert of more than 10 MiB skips the buffer, since it is larger than a full buffer.</p>
</div>

<div data-when="insert=sync" hidden>
<p>In sync mode, each insert is written on its own. Over the native protocol, the client gets the table's columns from the server, parses the rows itself and streams them as column blocks. Over HTTP, the query engine parses the rows from the request body. Either way, the query engine joins blocks until one reaches 1,048,449 rows or about 256 MiB before writing.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-sync.svg">

<p>The result: no wait for a flush. The tradeoff: every small insert still costs a part.</p>
</div>

<p><code>wait_for_async_insert</code> sets when an async insert is acknowledged.</p>

<div class="table-container">
<table>
  <thead>
    <tr><th>Mode</th><th>Parts written</th><th>Client acknowledged</th><th>Lost if the server crashes before the commit</th></tr>
  </thead>
  <tbody>
    <tr><td>Sync, <code>async_insert = 0</code></td><td>One per insert</td><td>After its part is committed</td><td>Only unacknowledged rows</td></tr>
    <tr><td>Async, <code>wait_for_async_insert = 1</code> (default)</td><td>One per flush</td><td>After the flush commits the part</td><td>Only unacknowledged rows</td></tr>
    <tr><td>Async, <code>wait_for_async_insert = 0</code></td><td>One per flush</td><td>When its rows are in the buffer</td><td>Acknowledged rows still in the buffer</td></tr>
  </tbody>
</table>
</div>

<p>A graceful shutdown flushes the buffer before the server stops.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>async_insert,
async_insert_max_data_size,
async_insert_max_query_number,
async_insert_busy_timeout_min_ms,
async_insert_busy_timeout_max_ms,
wait_for_async_insert,
async_insert_queue_flush_on_shutdown,
min_insert_block_size_rows,
min_insert_block_size_bytes
</code></pre>
</details>

<h3>3.2. Shard Routing</h3>

<p data-when="deployment!=sharded">Without shards, every row goes to the local <code>events</code>.</p>

<div data-when="deployment=sharded" hidden>
<p>In a sharded cluster, each row belongs on one shard, and the server that receives the insert is a replica of only one shard. <code>events_distributed</code> routes the rows:</p>

<ul>
<li><p>It computes the sharding key, <code>site_id</code>, for each row and maps it to a shard. Each shard owns as many slots as its weight, and a row goes to the slot of its key modulo the total. With two shards of weight one, the total is 2: site 42 goes to slot <code>42 % 2 = 0</code>, which is shard 1, and site 7 to slot <code>7 % 2 = 1</code>, which is shard 2.</p></li>
<li><p>By default, rows for the local shard, shard 1 on <code>s1-r1</code>, go straight into the local <code>events</code>.</p></li>
<li><p>Rows for other shard(s) are written to a file on local disk, in a directory for the destination shard, and the insert completes.</p></li>
<li><p>The <code>Distributed</code> sender reads each file, sends it to one replica of its shard as an insert into <code>events</code>, and deletes the file. After a failure it retries with growing delays.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-routing.svg">

<p data-when="insert=async">In async mode, <code>s1-r1</code> first buffers the insert as in <a href="#3-1-client-to-server">3.1</a>, and the shard 2 replica that receives the rows from the sender buffers them again before writing them.</p>

<p>The result: the client waits only for local writes, and a shard that is down does not fail the insert. The tradeoff: rows for other shards become visible only when the sender delivers them, and they are lost if the local disk fails before that. In foreground mode, which is off by default, the insert sends the rows to the shards itself and waits for them.</p>

<p>Without <code>internal_replication</code>, <code>events_distributed</code> writes the rows to every replica itself: <code>s1-r2</code> and each replica of shard 2 get a file of their own.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>distributed_foreground_insert,
prefer_localhost_replica,
distributed_background_insert_sleep_time_ms,
distributed_background_insert_max_sleep_time_ms,
internal_replication (cluster definition)
</code></pre>
</details>
</div>

<h3>3.3. Split by Partition</h3>

<p>A part holds rows of one partition only, so one block can become several parts. The table engine of <code>events</code> evaluates the partition key, <code>toYYYYMM(ts)</code>, for every row and splits the block into one block per month.<span data-when="deployment!=sharded"> The three rows become a block for <code>202610</code> with two rows and a block for <code>202611</code> with one.</span><span data-when="deployment=sharded" hidden> On <code>s1-r1</code>, the two rows for site 42 become a block for <code>202610</code> and a block for <code>202611</code>. On shard 2, the row for site 7 forms a single block for <code>202610</code>.</span></p>

<img data-when="deployment!=sharded" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-split.svg">
<img data-when="deployment=sharded" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-split-sharded.svg">

<p>Each of these blocks becomes its own part, so an insert that spans many partitions creates many small parts. ClickHouse rejects an insert block that touches more than 100 partitions.</p>

<p data-when="insert=async">In async mode, the flushed block also holds the rows of other inserts, and they land in the same partition blocks.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>max_partitions_per_insert_block,
throw_on_max_partitions_per_insert_block
</code></pre>
</details>

<h3>3.4. Sorting and Combining</h3>

<p>Every part is sorted by the sorting key, which is what lets the primary index (<a href="#3-5-writing-the-part">3.5</a>) and merges work without sorting again. Each partition block is sorted by <code>(site_id, ts)</code> before it is written, and the sort is skipped when the block is already in order.<span data-when="deployment!=sharded"> In <code>202610</code>, the row for site 7 moves ahead of the row for site 42.</span><span data-when="deployment=sharded" hidden> On each shard, every partition block here holds a single row, so nothing moves.</span></p>

<img data-when="deployment!=sharded" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-sort.svg">

<p data-when="engine=mergetree"><code>MergeTree</code> writes every row, and rows with the same key stay side by side.</p>

<p data-when="engine=replacing" hidden>By default, <code>ReplacingMergeTree</code> also applies its rule inside the block: of rows with the same key, only the one with the highest <code>ver</code> stays. This does the work of a merge early, for duplicates that arrive in the same block. The three rows have different keys, so all of them stay. A part written this way starts at level 1 instead of 0, because it is already combined.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>optimize_on_insert
</code></pre>
</details>

<h3>3.5. Writing the Part</h3>

<p>The table engine creates a temporary directory and writes the part's files there, so a half-written part is never visible. Parts with less than 10 MiB of uncompressed data are Compact, with all columns in one data file. Larger parts are Wide, with separate files for each column, so a query reads only the columns it needs. The parts of the three rows are Compact, and merges turn the data into Wide parts as it grows.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-part-files.svg">

<p><code>checksums.txt</code> is written last and records the size and hash of every data, mark and index file, which is how ClickHouse later recognizes a damaged part.</p>

<p>An index entry per row would make the index as large as the data. ClickHouse groups the rows of a part into granules of up to 8,192 rows and indexes only the first row of each, plus the last row of the part. A granule is the smallest unit a query reads. A <code>202610</code> part with 1,000,000 rows, as merges produce over time, is Wide and has 123 granules, since <code>1,000,000 / 8,192 = 122.07</code> rounds up to 123.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-granules.svg">

<p>In a Wide part, each column is compressed in blocks of 64 KiB to 1 MiB. For every granule, a column's marks file records which compressed block holds the granule's first row and where in the decompressed block it starts. One compressed block can hold several granules: <code>duration</code> takes four bytes per row, so a granule of 8,192 rows takes <code>8,192 × 4 = 32,768</code> bytes. A block closes at the first granule boundary at or past 64 KiB, which is <code>2 × 32,768 = 65,536</code> bytes, so granules 0 and 1 share the first block, and mark 1 points to offset 32,768 inside it.</p>

<p>The result: the primary index of a billion-row table has <code>1,000,000,000 / 8,192 ≈ 122,071</code> entries, plus one for the last row. At 8 bytes per entry, four for <code>site_id</code> and four for <code>ts</code>, that is under 1 MiB, which fits in memory. The tradeoff: a query that needs a single row still reads and decompresses a whole granule.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>min_bytes_for_wide_part,
index_granularity,
index_granularity_bytes,
min_compress_block_size,
max_compress_block_size
</code></pre>
</details>

<h3>3.6. Commit</h3>

<div data-when="deployment=single">
<p>A query must never see half of a part, so a part becomes visible in one step, under the table's parts lock:</p>

<ul>
<li><p>The table engine takes the next block number from a counter shared by the whole table.</p></li>
<li><p>It renames the temporary directory to the final name: <code>202610_1_1_<span data-when="engine=mergetree">0</span><span data-when="engine=replacing" hidden>1</span></code>, and <code>202611_2_2_<span data-when="engine=mergetree">0</span><span data-when="engine=replacing" hidden>1</span></code> for the second part.</p></li>
<li><p>It marks the part Active, and from then on new queries read it.</p></li>
</ul>

<img data-when="engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-single-mergetree.svg">
<img data-when="engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-single-replacing.svg">

<p>Each part commits on its own, so a query running during the insert can see the <code>202610</code> part without the <code>202611</code> part. The counter lives in memory and is rebuilt at startup from the highest block number on disk. A single server does not deduplicate inserts by default, so a retry after a timeout writes the rows again.</p>
</div>

<div data-when="deployment=replicated|sharded" hidden>
<p>Replicas accept inserts independently, so part names have to be agreed through Keeper, and a retried insert must not be written twice:</p>

<ul>
<li><p>Through its Keeper client, <code>s1-r1</code> asks Keeper for a block number in partition <code>202610</code>. Numbers count per partition and start at 0. The same request checks that the hash of the whole inserted block's data, combined with the partition ID, has not been seen before.</p></li>
<li><p>It renames the temporary directory to <code>202610_0_0_<span data-when="engine=mergetree">0</span><span data-when="engine=replacing" hidden>1</span></code>, and the <code>202611</code> part, numbered in its own partition, to <code>202611_0_0_<span data-when="engine=mergetree">0</span><span data-when="engine=replacing" hidden>1</span></code>.</p></li>
<li><p>In one atomic Keeper request, it adds the part to the table's log for the other replicas, records the data hash, and lists the part under its own replica.</p></li>
<li><p>Only when that request succeeds, the part become Active.</p></li>
</ul>

<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-sharded-replacing.svg">

<p>The result: a client that retries after a timeout doesn't create duplicates, because the hash is already in the Keeper and the block is skipped. A cleanup task on the schedule pool removes older hashes from Keeper, keeping the newest 10,000 and none created more than an hour before the newest one. The tradeoff: every part costs atleast two Keeper round trips, one for the block number and one for the commit. If the connection to Keeper drops mid-commit, the replica reconnects and checks whether its part reached Keeper, and the insert fails with <code>UNKNOWN_STATUS_OF_INSERT</code> only if Keeper stays unreachable.</p>
<p data-when="insert=async">In async mode, each buffered insert has its own hash, and the same request checks all of them. A retried insert is removed from the partition block, and the remaining rows are written.</p>

<p data-when="deployment=sharded" hidden><code>s1-r1</code> commits its two parts under <code>/clickhouse/tables/1/events</code>, and the shard 2 replica that receives the row for site 7 commits its part under <code>/clickhouse/tables/2/events</code>.</p>
</div>

<p>After each commit, the insert wakes the merge selection task on the schedule pool (<a href="#4-1-merge-selection">4.1</a>).</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>deduplicate_insert,
non_replicated_deduplication_window,
replicated_deduplication_window,
replicated_deduplication_window_seconds,
insert_deduplication_token
</code></pre>
</details>

<h3>3.7. Replication</h3>

<p data-when="deployment=single">A single server has no replicas, and the insert is complete after the commit.</p>

<div data-when="deployment=replicated|sharded" hidden>
<p><code>s1-r2</code> has to end up with the same parts as <code>s1-r1</code>, and <code>s1-r1</code> never pushes anything to it. Replication runs from the log in Keeper:</p>

<ul>
<li><p>A task on the schedule pool of <code>s1-r2</code> watches the table's log through the Keeper client. When <code>s1-r1</code> adds the entry for its new part, the watch fires.</p></li>
<li><p>The task copies the new entry into the Keeper queue of <code>s1-r2</code> and moves the replica's log pointer past it, in one request.</p></li>
<li><p>For a new part, the fetch executor of <code>s1-r2</code> picks an active replica that has the part, downloads the files from its interserver endpoint over HTTP, and checks every file against the hash sent with it.</p></li>
<li><p>It lists the part under its own replica in Keeper and marks it Active.<span data-when="deployment=sharded" hidden> On shard 2, the replica that did not receive the row copies the part the same way.</span></p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-replication.svg">

<p>The result: replicas converge from the log, and a replica that was offline catches up by reading the log from its pointer. If the log is trimmed past that pointer while the replica is offline, the replica is marked lost, and when it returns it copies the queue and part list of another replica and fetches the parts it lacks. The tradeoff: replication is asynchronous. The insert returns after <code>s1-r1</code> commits, so <code>s1-r2</code> lacks the part until its fetch completes. With <code>insert_quorum</code>, the insert waits until a given number of replicas have it.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>insert_quorum,
insert_quorum_timeout,
max_replicated_logs_to_keep,
interserver_http_port
</code></pre>
</details>
</div>

<h3>3.8. Acknowledgment and Durability</h3>

<p>An acknowledgment means the part is committed, not that it is on stable storage. ClickHouse does not fsync new parts by default. A committed part can still be in the operating system's page cache, so it survives a crash of the server process, but a power loss or kernel crash can lose or damage it.<span data-when="deployment=replicated|sharded" hidden> A replica that loses a part fetches it again from another replica.</span></p>

<p data-when="insert=async">With <code>wait_for_async_insert</code> disabled, the client is acknowledged as soon as its rows are buffered, and a crash before the flush loses them.</p>

<p>At startup, the server cleans up what a crash left behind:</p>

<ul>
<li><p>It deletes leftover temporary directories, they were never committed so no query has seen them.</p></li>
<li><p>When a merged part (<a href="#4-4-replacing-parts">4.4</a>) and its source parts are both on disk, it keeps the merged part Active and schedules the sources for removal.</p></li>
<li><p>It moves a part with missing or wrongly sized files to <code>detached</code>. If the part came from a merge and its source parts are still on disk, it loads those instead.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-sharded-replacing.svg">

<p data-when="deployment=replicated|sharded" hidden>A replica also compares its parts with its list in Keeper. It fetches the parts it is missing and detaches local parts that Keeper does not list.</p>

<p>The result: because commit is a rename, after a crash of the server process a part is either complete or a temporary directory that gets deleted. The tradeoff: inserts do not wait for an fsync, so after a power loss the latest parts can be lost, or damaged and detached, unless <code>fsync_after_insert</code> and <code>fsync_part_directory</code> are enabled.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>fsync_after_insert,
group_fsync_before_insert_finish,
fsync_part_directory,
wait_for_async_insert,
max_suspicious_broken_parts
</code></pre>
</details>

<h3>4. Merges</h3>

<h3>4.1. Merge Selection</h3>

<p>Inserts keep adding parts, and a query has to check every part of the partitions it reads. Background merges keep the number of parts low by combining small parts into larger ones. Consider two more inserts<span data-when="insert=async">, flushed separately,</span> add parts to <code>202610</code><span data-when="deployment=sharded" hidden> on shard 2</span>: a view of the pricing page of site 7, and the 09:05 view of site 7 sent again with a corrected duration<span data-when="engine=replacing" hidden> and <code>ver</code> 2</span>.</p>

<pre><code>INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES ('2026-10-20 18:30:00', 7, 1004, '/pricing', 20<span data-when="engine=replacing" hidden>, 1</span>);
INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES ('2026-10-14 09:05:00', 7, 1002, '/docs',    95<span data-when="engine=replacing" hidden>, 2</span>);
</code></pre>

<p>The merge selection task on the schedule pool decides what to merge in each table:</p>

<ul>
<li><p>It looks at the active parts of each partition in block order. A merge combines a run of adjacent parts, never parts of two partitions.</p></li>
<li><p>A run qualifies only when its total, with 5 MiB added to the size of every part, is at least a required factor times its largest part. The factor starts at five and falls toward two as the parts age, so a part is merged into something much larger than itself instead of being rewritten again and again.</p></li>
<li><p>Of the qualifying runs, it picks the one that removes the most parts for the least data.</p></li>
<li><p>The merges and mutations executor runs the merge. When nothing qualifies, the task waits longer before each new attempt, up to <span data-when="deployment=single">ten minutes</span><span data-when="deployment=replicated|sharded" hidden>one minute</span>.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-sharded-replacing.svg">

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-formula.svg">

<p>The required factor is <code>5 − 3 × min(1, a + p)</code>. The age term <code>a = (age − 10 s) / (T − 10 s)</code> uses the age of the youngest part, where T is one hour for a run under 1 MiB in total and grows with the logarithm of the run's size to 30 days at 100 GiB. The parts term <code>p = (parts in the partition − 10) / 40</code> counts only above ten parts. Both terms stay between 0 and 1. The three small parts of <code>202610</code> are under 2 KiB each, so with 5 MiB added to each, their ratio is just under 3. Here p is 0, and the factor reaches three at <code>10 + 3,590 × 2/3 ≈ 2,403</code> seconds, about 40 minutes after the last insert, and the parts merge into <code><span data-when="deployment=single">202610_1_4_</span><span data-when="deployment=replicated" hidden>202610_0_2_</span><span data-when="deployment=sharded" hidden>202610_0_2_</span><span data-when="engine=mergetree">1</span><span data-when="engine=replacing" hidden>2</span></code>.</p>

<p>The result: a part is merged only into a run two to five times its size, counted with the 5 MiB added to each part, which limits how often each row is rewritten. The tradeoff: <span data-when="deployment=single">when fewer than eight task slots of the merges and mutations executor are free</span><span data-when="deployment=replicated|sharded" hidden>when the replication queue holds more than 992 of its 1,000 allowed merges and mutations</span>, the size limit of new merges drops toward 1 MiB, so small merges keep running while large ones wait. Parts stop growing through merges at 150 GiB.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>max_bytes_to_merge_at_max_space_in_pool,
max_parts_to_merge_at_once,
merge_selector_base,
background_pool_size,
background_merges_mutations_concurrency_ratio,
max_replicated_merges_in_queue,
number_of_free_entries_in_pool_to_lower_max_size_of_merge,
max_bytes_to_merge_at_min_space_in_pool,
merge_selecting_sleep_ms,
max_merge_selecting_sleep_ms
</code></pre>
</details>

<h3>4.2. Merge Assignment</h3>

<p data-when="deployment=single">A single server selects and runs its own merges.</p>

<div data-when="deployment=replicated|sharded" hidden>
<p>Replicas must merge the same parts into the same result, or their sets of parts drift apart. Merges go through the log, like new parts:</p>

<ul>
<li><p>The merge selection task of any replica can select a merge, from the parts the replica has listed in Keeper.</p></li>
<li><p>It writes the merge to the table's log. Keeper accepts the write only if no other merge, mutation or partition operation was added to the log since the replica read it, so two replicas cannot add conflicting merges.</p></li>
<li><p>Every replica, the one that selected the merge included, reads the entry into its queue, and its merges and mutations executor runs the same merge on its own copy of the parts.</p></li>
</ul>

<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-sharded-replacing.svg">

<p>The result: replicas end up with identical parts, and each spends its own CPU instead of sending data over the network. The tradeoff: every replica does the merge work. A replica that misses a source part downloads the merged part instead, and so does one whose merge entry is more than an hour old, with source parts of at least 10 GiB, when another replica already has the merged part.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>always_fetch_merged_part,
prefer_fetch_merged_part_time_threshold,
prefer_fetch_merged_part_size_threshold,
execute_merges_on_single_replica_time_threshold
</code></pre>
</details>
</div>

<h3>4.3. Rows with the Same Key</h3>

<p>A merge reads its source parts in sorting-key order and writes one sorted part. The table engine decides what happens to rows with equal keys. The two views of site 7 at 09:05 share the key <code>(7, 2026-10-14 09:05:00)</code>.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-sharded-replacing.svg">

<p data-when="engine=mergetree"><code>MergeTree</code> keeps both. Its sorting key orders the rows but does not make them unique, so a query sees both views.</p>

<p data-when="engine=replacing" hidden><code>ReplacingMergeTree</code> keeps only the row with the highest <code>ver</code>, so the view with duration 95 replaces the one with 12. A key detail: this happens only to rows that meet in the same merge. Duplicates stay until one merge covers all the parts that hold them, and rows in different partitions are never combined.</p>

<p>Large merges into Wide parts, with at least 131,072 rows and 11 columns outside the sorting key<span data-when="engine=replacing" hidden> and <code>ver</code></span>, sort the key columns<span data-when="engine=replacing" hidden> and <code>ver</code></span> first and then copy the other columns one at a time, to keep memory low. The merges of <code>events</code> have too few rows and columns for that and read all columns together.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>vertical_merge_algorithm_min_columns_to_activate,
vertical_merge_algorithm_min_rows_to_activate
</code></pre>
</details>

<h3>4.4. Replacing Parts</h3>

<p>A merge creates a new part, and the old ones have to disappear without breaking the queries that read them:</p>

<ul>
<li><p>The merged part is written to a temporary directory and committed like an inserted part, under the parts lock.</p></li>
<li><p>In the same step, the source parts become Outdated, and new queries no longer see them.</p></li>
<li><p>A query that started earlier keeps reading the source parts, because it holds references to them.</p></li>
<li><p>A cleanup task on the schedule pool deletes an Outdated part when no query holds it and it has been Outdated for eight minutes. The task runs every 30 seconds to 5 minutes.<span data-when="deployment=replicated|sharded" hidden> The replica also removes it from its list in Keeper.</span></p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-sharded-replacing.svg">

<p>The result: queries never see a half-finished merge and never lose a part they are reading.</p>

<p>When inserts outpace merges, the number of active parts grows. When one partition of a table reaches 1,000 active parts, every insert into the table waits <code>1 s × (parts − 999) / 2,000</code>, and at least 10 milliseconds. At 3,000 parts, inserts are rejected with <code>TOO_MANY_PARTS</code>. Neither happens when that partition's parts average over 1 GiB. <code>OPTIMIZE TABLE events FINAL</code> forces each partition into one part, regardless of the 150 GiB limit.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>old_parts_lifetime,
cleanup_delay_period,
max_cleanup_delay_period,
parts_to_delay_insert,
parts_to_throw_insert,
max_avg_part_size_for_too_many_parts,
min_delay_to_insert_ms,
max_delay_to_insert
</code></pre>
</details>

<h3>5. Query</h3>

<p>A query for the views and average time on page of site 7 in October, run before the parts of <code>202610</code> are merged:</p>

<pre><code>SELECT site_id, count() AS views, avg(duration) AS avg_duration
FROM <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span>
WHERE site_id = 7 AND ts &gt;= '2026-10-01' AND ts &lt; '2026-11-01'
GROUP BY site_id;
</code></pre>

<h3>5.1. Parse, Analyze and Plan</h3>

<p>The query engine runs a query through four stages: the parser builds a syntax tree, the analyzer resolves names and types into a query tree, the planner turns it into a plan of steps, and optimization passes rewrite the plan. Two rewrites matter here. The <code>WHERE</code> conditions are handed to the read step, which uses them to skip parts and granules (<a href="#5-4-partition-pruning-and-primary-index">5.4</a>), and they become a <code>PREWHERE</code>, which reads columns in steps (<a href="#5-5-reading-and-execution">5.5</a>).</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-plan.svg">

<p>The plan becomes a pipeline of processors, and the executor runs it on a pool of threads, one per CPU core by default. A large read (<a href="#5-5-reading-and-execution">5.5</a>) splits into up to one stream per thread, and each stream aggregates its own rows before the results are combined. A small read, like this one, runs as a single stream.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>max_threads,
optimize_move_to_prewhere
</code></pre>
</details>

<h3>5.2. Sending to Shards</h3>

<p data-when="deployment!=sharded">Without shards, the server runs the whole query on its local <code>events</code>.<span data-when="deployment=replicated" hidden> It reads its own replica's parts, which can lag behind the other replica.</span></p>

<div data-when="deployment=sharded" hidden>
<p><code>events_distributed</code> holds no data, so the query has to run on the shards:</p>

<ul>
<li><p>On <code>s1-r1</code>, the server that received the query, <code>events_distributed</code> sends it to every shard, even though only shard 2 has rows for site 7, because skipping shards is off by default.</p></li>
<li><p>For each shard it picks one replica: the local one when this server belongs to the shard, otherwise the replica with the fewest recent errors, and a random one when several are tied. A replica that lags five minutes or more behind is used only when every replica of the shard lags.</p></li>
<li><p>The chosen replica of each shard runs the query on its local <code>events</code> up to an intermediate state of the aggregation and returns those states instead of rows.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-shards.svg">

<p>The result: only small partial results cross the network. The tradeoff: every shard works on every query. With <code>optimize_skip_unused_shards</code>, the condition on the sharding key sends this query to shard 2 only.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>optimize_skip_unused_shards,
load_balancing,
prefer_localhost_replica,
max_replica_delay_for_distributed_queries,
fallback_to_stale_replicas_for_distributed_queries
</code></pre>
</details>
</div>

<h3>5.3. Part Snapshot</h3>

<p>Inserts and merges change the set of parts while a query runs, when the analyzer resolves <code>events</code> the table engine takes a snapshot of the Active parts and holds a reference to each. The query reads only those parts, so parts committed later are invisible to it, and parts replaced during the query stay on disk at least until it ends.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-sharded-replacing.svg">

<p>The result: each query reads a consistent set of parts. The list of parts is locked only while it is copied, so inserts and merges continue during the read.</p>

<h3>5.4. Partition Pruning and Primary Index</h3>

<p>Pruning skips data before it is read, at two levels. First, whole parts: each part records its partition value and the earliest and latest <code>ts</code> it holds, so the October condition rules out the <code>202611</code> part without opening it.</p>

<p>Then granules inside each remaining part. <code>site_id = 7</code> fixes the first key column and the October range bounds the second, so a binary search over the primary index finds the first and last granule that can hold matching rows.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-pk.svg">

<p>On the 1,000,000-row part from <a href="#3-5-writing-the-part">3.5</a>, the search keeps granules 1 to 3. Granule 1 starts with site 3 and is still kept, because its last rows can be site 7: the index only knows where each granule starts. The tradeoff: a condition that skips the first key column, such as one on <code>ts</code> alone, cannot use a binary search. It can rule out a granule only when its first and next index entries have the same <code>site_id</code> and their <code>ts</code> values miss the condition, so it skips few granules when each site spans few granules.</p>

<h3>5.5. Reading and Execution</h3>

<p>The table engine splits a read into tasks of granules from one part and gives each stream a share of them. A stream that finishes its share takes tasks from the share of another, and the tasks at the end of the read are smaller, so no stream is left working alone on a large task. Granules 1 to 3 of that part are a small read and run as one stream. For each granule, the read step uses the column's mark to find the compressed block, decompresses it, and reads from the granule's offset.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-read.svg">

<p>The <code>PREWHERE</code> from <a href="#5-1-parse-analyze-and-plan">5.1</a> runs as one step per condition column. By default, a condition on an earlier column of the sorting key runs later, so the read takes <code>ts</code> and keeps the rows in October, then reads <code>site_id</code> and keeps site 7, then reads <code>duration</code>. <code>user_id</code> and <code>url</code> are never read. A later step reads each granule only up to its last remaining row, and skips a granule with no remaining row, when the rows cut this way are more than half of the block being read. This saves the most when a condition rejects whole granules.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>merge_tree_min_rows_for_concurrent_read,
merge_tree_min_bytes_for_concurrent_read,
merge_tree_min_read_task_size,
merge_tree_read_end_tasks_per_stream,
move_primary_key_columns_to_end_of_prewhere
</code></pre>
</details>

<h3>5.6. Rows Not Yet Combined and FINAL</h3>

<p data-when="engine=mergetree"><code>MergeTree</code> does not combine rows and does not support <code>FINAL</code>, so the query counts both views of 09:05, before and after merges: three views and an average of <code>(12 + 95 + 20) / 3 = 42.33</code> seconds.</p>

<div data-when="engine=replacing" hidden>
<p><code>ReplacingMergeTree</code> combines rows across parts only when the parts merge. Before the merge, the 09:05 view is in two parts, and the query counts it twice.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-final.svg">

<p><code>FINAL</code> makes the read do the merge's work. Rows from parts whose key ranges overlap are combined on the fly with the same rule as a merge, within each partition, and ranges that overlap nothing are read as they are when their part has level 1 or higher, because such a part is already combined.</p>

<p>The result: correct counts before merges finish, two views and an average of <code>(95 + 20) / 2 = 57.5</code> seconds. The tradeoff: the cost grows with the amount of overlapping data, and without <code>FINAL</code> the result is exact only after one merge has covered every part that holds a duplicate.<span data-when="deployment=sharded" hidden> Rows with the same key are always on the same shard, because <code>site_id</code> is the sharding key, so <code>FINAL</code> on each shard is enough.</span></p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>final,
do_not_merge_across_partitions_select_final,
enable_automatic_decision_for_merging_across_partitions_for_final,
split_parts_ranges_into_intersecting_and_non_intersecting_final
</code></pre>
</details>
</div>

<h3>5.7. Combining Shard Results</h3>

<p data-when="deployment!=sharded">The query runs on one server, so there are no shard results to combine.</p>

<p data-when="deployment=sharded" hidden>The query engine on <code>s1-r1</code> merges the partial states of the two shards. <code>avg</code> travels as a sum and a count, so the average is computed only after the states of all shards are combined: shard 2 reports<span data-when="engine=replacing" hidden>, without <code>FINAL</code>,</span> a sum of <code>12 + 95 + 20 = 127</code> seconds and a count of 3, shard 1 reports nothing, and <code>s1-r1</code> computes <code>127 / 3 = 42.33</code>.</p>

<h3>6. Updates and Deletes</h3>

<p>Changing a row means writing new data, because parts are immutable. ClickHouse can rewrite parts, mark rows as deleted, or drop whole parts, and each costs less than the one before.<span data-when="engine=replacing" hidden> With <code>ReplacingMergeTree</code>, an update can also be a plain insert (<a href="#6-2-lightweight-deletes-and-updates">6.2</a>).</span></p>

<h3>6.1. Mutations</h3>

<p><code>ALTER TABLE ... UPDATE</code> and <code>ALTER TABLE ... DELETE</code> change existing rows, and a mutation carries out the change in the background. The example runs after the merge in <a href="#4-1-merge-selection">4.1</a>:</p>

<pre><code>ALTER TABLE events<span data-when="deployment=sharded" hidden> ON CLUSTER main</span> UPDATE url = '/docs/start' WHERE url = '/docs';
</code></pre>

<ul>
<li><p>The mutation gets a version number from the same counter as block numbers.<span data-when="deployment=single"> It is stored in a file in the table directory.</span><span data-when="deployment=replicated" hidden> It is stored in Keeper, with a number for each partition.</span><span data-when="deployment=sharded" hidden> It is stored in Keeper, with a number for each partition.</span></p></li>
<li><p>Every part whose block numbers are below the mutation version gets a new part named with that version. Parts with matching rows are rewritten, and the others are hardlinked under the new name. Parts inserted later have higher block numbers and are left alone.</p></li>
<li><p>The merges and mutations executor writes each new part. In a Wide part, only the changed columns are written and the other files are hardlinked. A Compact part, such as those of <code>events</code>, and any <code>ALTER TABLE ... DELETE</code> rewrite every column.</p></li>
<li><p>The new part replaces the old one the same way a merged part does.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-sharded-replacing.svg">

<p>The result: the statement returns immediately, and the change appears part by part as the rewrites finish. The tradeoff: changing one row rewrites every part that can hold it, so mutations suit rare, bulk changes.<span data-when="deployment=replicated|sharded" hidden> The replica that runs the statement adds the mutation to Keeper. The merge selection task of any replica then writes a rewrite entry for each part to the log, the same way it writes a merge, and every replica runs them.</span><span data-when="deployment=sharded" hidden> <code>events_distributed</code> does not accept mutations, so they run on <code>events</code> with <code>ON CLUSTER</code>. The DDL worker of one replica in each shard runs the statement.</span></p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>mutations_sync,
number_of_mutations_to_delay,
number_of_mutations_to_throw
</code></pre>
</details>

<h3>6.2. Lightweight Deletes and Updates</h3>

<p><code>DELETE FROM events WHERE ...</code> marks rows instead of removing them, it runs as a mutation that writes one hidden column, <code>_row_exists</code>, with 0 for every deleted row. In a Wide part, every other file is hardlinked, so the delete writes one small column in each part with deleted rows. A Compact part with deleted rows, such as those of <code>events</code>, is rewritten whole.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-lightweight-delete.svg">

<p>Queries skip marked rows right away, and the rows disappear for good the next time the part is merged. By default, the statement waits until the marks are written<span data-when="deployment=replicated|sharded" hidden> on every replica</span>.<span data-when="deployment=sharded" hidden> On a sharded cluster, it runs on <code>events</code> with <code>ON CLUSTER</code>.</span></p>

<p><code>UPDATE events SET ...</code> writes a small patch part that holds the new values and the position of each changed row, and queries apply patches on read until a merge applies them for good. <code>events</code> as defined does not support it: the table needs <code>enable_block_number_column</code> and <code>enable_block_offset_column</code>, which add hidden columns for the position of each row, and both are off by default.</p>

<p data-when="engine=replacing" hidden>With <code>ReplacingMergeTree</code>, an update is an insert of the row with a higher <code>ver</code>, like the corrected 09:05 view in <a href="#4-1-merge-selection">4.1</a>. A delete works the same way with an <code>is_deleted</code> column, which the table has to declare: a row inserted with <code>is_deleted = 1</code> wins like any newer version, and queries with <code>FINAL</code> skip it.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>lightweight_deletes_sync,
enable_block_number_column,
enable_block_offset_column
</code></pre>
</details>

<h3>6.3. Dropping Partitions and TTL</h3>

<p>The cheapest delete removes whole parts. <code>ALTER TABLE events<span data-when="deployment=sharded" hidden> ON CLUSTER main</span> DROP PARTITION 202501</code> takes every part of an old month, January 2025, out of the active set in one step, without reading any rows. The parts' files are deleted as soon as no query reads them, without the eight-minute wait of merged parts.<span data-when="deployment=replicated|sharded" hidden> The drop goes through the log, and the common executor of every replica drops the same parts.</span></p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-drop-ttl.svg">

<p>A delete TTL, such as <code>TTL ts + INTERVAL 1 YEAR DELETE</code>, removes rows by age during merges. A part whose rows have all expired is dropped whole. A part with some expired rows gets a merge that rewrites it without them, at most every four hours per partition.</p>

<p>The result: with a partition per month, removing a month of old data costs no more than a metadata change.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>merge_with_ttl_timeout,
ttl_only_drop_parts
</code></pre>
</details>

<h3>7. Storage Locations</h3>

<h3>7.1. Disks and Volumes</h3>

<p>Fast disks are small and large disks are slow, so ClickHouse lets a table spread its parts over several. A storage policy lists volumes in order, and each volume is a group of disks. Without a storage configuration, there is one volume, <code>default</code>, with one local disk at <code>/var/lib/clickhouse/</code>, and every part so far lives there. A table can switch only to a policy that keeps the volumes and disks of its current one, so a policy such as <code>hot_cold</code> keeps <code>default</code> as its first volume, with the disks <code>default</code> and <code>nvme2</code>, and adds a second volume, <code>cold</code>, with an <code>s3</code> disk (<a href="#7-2-object-storage">7.2</a>):</p>

<pre><code>ALTER TABLE events<span data-when="deployment!=single" hidden> ON CLUSTER main</span> MODIFY SETTING storage_policy = 'hot_cold';
</code></pre>

<p data-when="deployment!=single" hidden>A setting change applies only to the replica that runs it, so the statement uses <code>ON CLUSTER</code>.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-policy.svg">

<ul>
<li><p>An insert writes its part to the first volume with room, and spreads parts across the disks of that volume in turn. A merge never writes to a volume before the volumes of its source parts.</p></li>
<li><p>A volume can cap the size of a part, so merged parts larger than the cap go to the next volume.</p></li>
<li><p>When the policy has several volumes, a schedule pool task finds disks with less than 10% free space, except on the last volume, and the move executor moves their largest parts to the next volume.</p></li>
</ul>

<p>A move copies the part to the target disk and then swaps it in, so queries read the old copy until the switch.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>storage_configuration (server config),
move_factor,
max_data_part_size_bytes,
background_move_pool_size
</code></pre>
</details>

<h3>7.2. Object Storage</h3>

<p>Object storage is cheap and durable, but an object cannot be renamed or appended to, and every commit renames a part directory. An <code>s3</code> disk solves this by keeping the part's metadata on the local disk. Each file of a part is a small local file that lists the keys of its objects in the bucket, and the objects get random names.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-s3.svg">

<p>Objects are never modified, writing a file creates a new object, and renaming a part moves only local metadata files. Hardlinks, which mutations use for unchanged files, become reference counts in the metadata, where 0 means no other part links the file.</p>

<p>The tradeoff: the local metadata is the only map from parts to objects, so losing the local disk loses this server's copy of the table even though the data is still in the bucket. On a single server, that is the whole table. Each replica also writes its own copy of every object, because sharing objects between replicas, zero-copy replication, is experimental and off by default.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>allow_remote_fs_zero_copy_replication,
metadata_type (disk config)
</code></pre>
</details>

<h3>7.3. TTL Moves</h3>

<p>Recent data is queried most, so older parts can live on cheaper storage:</p>

<pre><code>ALTER TABLE events<span data-when="deployment=sharded" hidden> ON CLUSTER main</span> MODIFY TTL ts + INTERVAL 30 DAY TO VOLUME 'cold';
</code></pre>

<p>A move rule applies to whole parts: a part moves when its newest row passes the TTL, so rows of one part never end up on two volumes. By 2026-11-20, the merged <code>202610</code> part<span data-when="deployment=sharded" hidden> on shard 2</span>, whose newest view is from 2026-10-20, has moved to <code>cold</code>, because <code>2026-10-20 + 30 days = 2026-11-19</code> has passed. The <code>202611</code> part<span data-when="deployment=sharded" hidden> on shard 1</span>, whose newest view is from 2026-11-02, stays until <code>2026-11-02 + 30 days = 2026-12-02</code>.<span data-when="deployment=sharded" hidden> On shard 1, the <code>202610</code> part holds only the 2026-10-14 view of site 42 and moves on <code>2026-10-14 + 30 days = 2026-11-13</code>.</span></p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-ttl.svg">

<p>The same schedule pool task that checks free space selects these parts, and the move executor moves them. A part that has already expired when it is inserted goes straight to the destination, and a merge whose result has already expired writes it there too.</p>

<h3>7.4. Caches</h3>

<p>Reading from disk, and even more from object storage, is slow compared to memory, so each server keeps seven independent caches, from whole query results down to pieces of remote files:</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-caches.svg">

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>use_query_cache,
query_cache_ttl,
use_query_condition_cache,
use_primary_key_cache,
mark_cache_size,
use_uncompressed_cache,
page_cache_max_size,
cache disk (server config)
</code></pre>
</details>

<h3>8. End to End</h3>

<img data-when="deployment=single;insert=async" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-single-async.svg">
<img data-when="deployment=single;insert=sync" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-single-sync.svg">
<img data-when="deployment=replicated;insert=async" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-replicated-async.svg">
<img data-when="deployment=replicated;insert=sync" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-replicated-sync.svg">
<img data-when="deployment=sharded;insert=async" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-sharded-async.svg">
<img data-when="deployment=sharded;insert=sync" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-route-sharded-sync.svg">

<div data-when="deployment=single;engine=mergetree;insert=async">
<div class="slider" id="e2eSingleMergetree">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree/e2e-Page-7.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eSingleMergetree')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eSingleMergetree')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eSingleMergetree')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eSingleMergetree')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=single;engine=mergetree;insert=sync" hidden>
<div class="slider" id="e2eSingleMergetreeSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-mergetree-sync/e2e-Page-7.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eSingleMergetreeSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eSingleMergetreeSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eSingleMergetreeSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eSingleMergetreeSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=single;engine=replacing;insert=async" hidden>
<div class="slider" id="e2eSingleReplacing">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing/e2e-Page-7.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eSingleReplacing')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eSingleReplacing')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eSingleReplacing')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eSingleReplacing')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=single;engine=replacing;insert=sync" hidden>
<div class="slider" id="e2eSingleReplacingSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/single-replacing-sync/e2e-Page-7.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eSingleReplacingSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eSingleReplacingSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eSingleReplacingSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eSingleReplacingSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=replicated;engine=mergetree;insert=async" hidden>
<div class="slider" id="e2eReplicatedMergetree">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree/e2e-Page-8.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eReplicatedMergetree')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eReplicatedMergetree')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eReplicatedMergetree')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eReplicatedMergetree')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=replicated;engine=mergetree;insert=sync" hidden>
<div class="slider" id="e2eReplicatedMergetreeSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-mergetree-sync/e2e-Page-8.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eReplicatedMergetreeSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eReplicatedMergetreeSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eReplicatedMergetreeSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eReplicatedMergetreeSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=replicated;engine=replacing;insert=async" hidden>
<div class="slider" id="e2eReplicatedReplacing">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing/e2e-Page-8.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eReplicatedReplacing')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eReplicatedReplacing')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eReplicatedReplacing')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eReplicatedReplacing')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=replicated;engine=replacing;insert=sync" hidden>
<div class="slider" id="e2eReplicatedReplacingSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/replicated-replacing-sync/e2e-Page-8.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eReplicatedReplacingSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eReplicatedReplacingSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eReplicatedReplacingSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eReplicatedReplacingSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=sharded;engine=mergetree;insert=async" hidden>
<div class="slider" id="e2eShardedMergetree">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-8.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree/e2e-Page-9.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eShardedMergetree')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eShardedMergetree')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eShardedMergetree')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eShardedMergetree')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=sharded;engine=mergetree;insert=sync" hidden>
<div class="slider" id="e2eShardedMergetreeSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-8.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-mergetree-sync/e2e-Page-9.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eShardedMergetreeSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eShardedMergetreeSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eShardedMergetreeSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eShardedMergetreeSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=sharded;engine=replacing;insert=async" hidden>
<div class="slider" id="e2eShardedReplacing">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-8.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing/e2e-Page-9.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eShardedReplacing')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eShardedReplacing')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eShardedReplacing')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eShardedReplacing')" class="next black-button">Next</button>
  </div>
</div>
</div>

<div data-when="deployment=sharded;engine=replacing;insert=sync" hidden>
<div class="slider" id="e2eShardedReplacingSync">
  <div class="slides center-image-0 center-image-100">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-1.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-2.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-3.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-4.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-5.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-6.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-7.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-8.svg" class="slide">
    <img src="./assets/img/posts/clickhouse/e2e/sharded-replacing-sync/e2e-Page-9.svg" class="slide">
  </div>
  <div class="controls">
    <button onclick="plusSlides(-1, 'e2eShardedReplacingSync')" class="prev black-button">Prev</button>
    <button onclick="playSlides('e2eShardedReplacingSync')" class="play black-button">Play</button>
    <button onclick="stopSlides('e2eShardedReplacingSync')" class="stop black-button" hidden>Stop</button>
    <button onclick="plusSlides(1, 'e2eShardedReplacingSync')" class="next black-button">Next</button>
  </div>
</div>
</div>

<p><span data-when="deployment=sharded" hidden>On <code>s1-r1</code>, <code>events_distributed</code> routes the 09:05 view to shard 2, and the <code>Distributed</code> sender delivers it. </span>The view is <span data-when="insert=async">buffered in the async insert queue, </span>split into the <code>202610</code> block, sorted, and written as a temporary part by the table engine, then committed<span data-when="deployment=replicated|sharded" hidden> through Keeper and fetched by the second replica</span>. Two later inserts add parts, and the merges and mutations executor combines the three into one, where <span data-when="engine=mergetree"><code>MergeTree</code> keeps both versions of the view</span><span data-when="engine=replacing" hidden><code>ReplacingMergeTree</code> keeps only the version with <code>ver</code> 2</span>. A query reads only the merged part, and the cleanup task removes the source parts when no query holds them and they have been Outdated for eight minutes.</p>

<h3>9. References</h3>

<pre style="max-height: 180px"><code>[1] R. Schulze, T. Schreiber, I. Yatsishin, R. Dahimene, A. Milovidov, "ClickHouse - Lightning Fast Analytics for Everyone," Proc. VLDB Endow., vol. 17, no. 12, 2024. [Online]. Available: https://www.vldb.org/pvldb/vol17/p3731-schulze.pdf
[2] "ClickHouse - Lightning Fast Analytics for Everyone," VLDB 2024 talk, [Online]. Available: https://www.youtube.com/watch?v=7QXKBKDOkJE
[3] "ClickHouse source code," ClickHouse, Inc., [Online]. Available: https://github.com/ClickHouse/ClickHouse
[4] "Architecture overview," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/development/architecture
[5] "MergeTree," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/engines/table-engines/mergetree-family/mergetree
[6] "ReplacingMergeTree," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replacingmergetree
[7] "Part merges," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/merges
[8] "Asynchronous inserts," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/optimize/asynchronous-inserts
[9] "Data replication," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/engines/table-engines/mergetree-family/replication
[10] "Distributed table engine," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/engines/table-engines/special/distributed
[11] "Mutations," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/guides/developer/mutations
[12] "Lightweight delete," ClickHouse Docs, [Online]. Available: https://clickhouse.com/docs/guides/developer/lightweight-delete
</code></pre>

