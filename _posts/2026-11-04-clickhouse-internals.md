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

<p>ClickHouse started in 2009 at Yandex as a filter and aggregation operator for web-scale log data, the click records of the Yandex.Metrica web analytics service. It was open-sourced in 2016.</p>

<h3>1. Core Concepts</h3>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-core-concepts.svg">

<h3>1.1. Overview</h3>

<p>ClickHouse runs on a single server or on a cluster with sharding, replication, or both. Every server runs the same binary, with the same storage format and query engine. A cluster uses the <code>Distributed</code> table engine for sharding, the <code>ReplicatedMergeTree</code> engines for replication, and ClickHouse Keeper for coordination.</p>

<div class="np-note">
<p>ClickHouse Cloud replaces <code>ReplicatedMergeTree</code> with <code>SharedMergeTree</code>, a table engine family built on shared object storage.</p>
</div>

<h3>1.2. Server</h3>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-server-anatomy.svg">

<p>A client sends a query to a protocol handler. The query engine plans and executes the query. It reads and writes table data using table engines, and external data using integration engines.</p>

<p>Background tasks include merging parts, applying updates and deletes, fetching parts from other replicas, moving parts between disks, removing old parts, and sending queued inserts of <code>Distributed</code> tables. They run on dedicated thread pools, separate from query execution.</p>

<div class="table-container">
<table>
  <thead>
    <tr><th>Component</th><th>Responsibility</th></tr>
  </thead>
  <tbody>
    <tr><td>Protocol handlers</td><td>Client sessions over native TCP (port <code>9000</code>), HTTP (<code>8123</code>), MySQL (<code>9004</code>) and PostgreSQL (<code>9005</code>)</td></tr>
    <tr><td>Query engine</td><td>Parsing, analysis, planning and execution of queries</td></tr>
    <tr><td>Table engines</td><td>Storage of table data</td></tr>
    <tr><td>Integration engines</td><td>Table engines and table functions for external systems, such as <code>S3</code>, <code>MySQL</code> and <code>Kafka</code></td></tr>
    <tr><td>Shared services</td><td>Thread pools, caches, role-based access control, backups and monitoring</td></tr>
  </tbody>
</table>
</div>

<h3>1.3. Table Engines</h3>

<p>Every table has a table engine. The engine decides how and where the table's data is stored, which queries the table supports, and whether it is replicated.</p>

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
    <tr><td><code>Buffer</code></td><td>RAM, then another table</td><td>Buffers inserts and flushes them to another table when time, row or byte thresholds are reached. Reads see both</td></tr>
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

<p>A <code>MergeTree</code> table stores its rows in parts. A part is a directory holding some of the table's rows, sorted by the table's sorting key, which is set by its <code>ORDER BY</code> clause. Parts are never modified once written: inserts and background merges write new parts, and the parts a merge combines are removed afterwards. The design is based on the log-structured merge tree (LSM tree).</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-lsm.svg">

<p>A partition is the set of parts with the same value of the partition key, an expression set by the table's <code>PARTITION BY</code> clause. A part never holds rows of two partitions, and a merge combines parts of a single partition only. Partitions have no directory of their own: part directories sit side by side in the table's directory, and each part's name starts with its partition ID.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-table-dir-sharded-replacing.svg">

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-part-name.svg">

<p>The partition ID comes from the partition-key value. For an integer, such as <code>202610</code> for October 2026, the ID is the number itself. For other types, such as a string, it is a hash of the value. A table without a partition key has a single partition, with the ID <code>all</code>.</p>

<p>Each part written by an insert gets a new block number, used as both its min and max block. Block numbers are handed out in increasing order. A merged part takes the lowest min block and the highest max block of its source parts, so it covers the block numbers of all its sources. The level of a part written by an insert is 0, or 1 when the engine has already combined its rows at insert, as <code>ReplacingMergeTree</code> does by default, and a merged part's level is one higher than the highest level of its sources.</p>

<h3>1.5. Shards, Replicas and Keeper</h3>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-cluster-anatomy.svg">

<p>In a sharded cluster, a table's rows are divided between shards, each holding a different subset. Each shard has one or more replicas: servers that store the same rows. Every server has its own local table. A <code>Distributed</code> table reads from the local tables of all shards and sends each inserted row to one shard, chosen by a sharding key. It stores no rows of its own. By default, inserts waiting to be sent are queued on local disk.</p>

<p>With a <code>Replicated</code> engine, such as <code>ReplicatedMergeTree</code>, the replicas of a shard keep the same parts of a table. Replication is per table, asynchronous, and has no primary: any replica accepts inserts, and the other replicas copy the new part. Each replica follows a shared log of changes, such as new parts and merges, stored in Keeper.</p>

<p>Keeper is a coordination service, compatible with ZooKeeper, used for replication and for <code>ON CLUSTER</code> statements, which run a statement on every server of a cluster. It uses the Raft consensus algorithm and runs as its own process or inside a ClickHouse server. Its state for a replicated table includes the replication log, each replica's list of parts, block numbers per partition, and hashes of recent inserts for deduplication. For <code>ON CLUSTER</code> statements, it stores a single queue that every server of the cluster reads.</p>

<h3>2. The Example</h3>

<h3>2.1. Table Definition</h3>

<p>Consider a table for page views, called <code>events</code>, with each row representing a view. Since storage depends on the table engine, some details change with the engine: all <code>MergeTree</code> engines write the same part format, but they differ in how rows with the same sorting-key are combined, and <code>ReplacingMergeTree</code> adds a column for it, <code>ver</code>.</p>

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

<p>ClickHouse has three deployment models: a single server, a replicated cluster, and a sharded + replicated cluster.</p>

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

<p data-when="deployment=single">On a single server, <code>events</code> is a local table and <code>Keeper</code> is not used. The server reloads its definition from disk at startup.</p>

<div data-when="deployment=replicated|sharded" hidden>
<p><code>ON CLUSTER</code> queues the statement in Keeper. Every server of the cluster runs it and fills in <code>{shard}</code> and <code>{replica}</code> from its own configuration, which creates its local <code>events</code> and adds it to its shard's replicas in Keeper. Replicas of a shard share one replication log and copy each other's parts. All servers need and use the same definition of the <code>main</code> cluster.</p>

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
<p>Each shard has its own replication log, so shards never exchange parts. Inserts and queries go through <code>events_distributed</code>, a <code>Distributed</code> table that stores no rows and forwards them to the local <code>events</code> of each shard. It sends each row to the shard chosen by <code>site_id</code>. With <code>internal_replication</code> set in the cluster definition, the row goes to one replica and replication copies it to the other. Otherwise <code>events_distributed</code> writes it to every replica.</p>

<pre><code>CREATE TABLE events_distributed ON CLUSTER main AS events
ENGINE = Distributed(main, default, events, site_id);
</code></pre>
</div>


<h3>3. Insert</h3>

<h3>3.1. Client to Server</h3>

<p>Consider an insert of three page views, two in October and one in November:</p>

<pre><code>INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES
    ('2026-10-14 09:00:00', 42, 1001, '/pricing', 30<span data-when="engine=replacing" hidden>, 1</span>),
    ('2026-10-14 09:05:00', 7,  1002, '/docs',    12<span data-when="engine=replacing" hidden>, 1</span>),
    ('2026-11-02 10:00:00', 42, 1003, '/blog',    45<span data-when="engine=replacing" hidden>, 1</span>);
</code></pre>

<p>Every block of rows the server writes becomes at least one part on disk, and every part is a directory of files that a merge has to rewrite later. A client that writes one row at a time would create a part per row. ClickHouse has two insert modes, and async mode avoids this.</p>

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
<li><p>The client sends the <code>INSERT</code> with its rows. The server does not parse text rows yet. It adds them to an in-memory buffer shared by every insert with the same query text, user, roles and settings.</p></li>
<li><p>The buffer is flushed when it holds 10 MiB of data or when a timeout of 50 to 200 milliseconds runs out. The timeout grows while inserts keep arriving, so a busy table collects more rows per flush.</p></li>
<li><p>On flush, a background thread parses all the buffered rows into one block, a batch of rows held in memory column by column, and writes it.</p></li>
<li><p>By default, each client is acknowledged only after the flush has written its rows.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-async.svg">

<p>The result: a thousand small inserts per second become a few parts per second. The tradeoff is latency, because an insert waits for the flush. An insert of more than 10 MiB skips the buffer, since it already makes a large part.</p>
</div>

<div data-when="insert=sync" hidden>
<p>In sync mode, each insert is written on its own. Over the native protocol, the client gets the table's columns from the server, parses the rows itself and streams them as column blocks. Over HTTP, the server parses the rows from the request body. Either way, the server joins small blocks into larger ones before writing.</p>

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
async_insert_busy_timeout_min_ms,
async_insert_busy_timeout_max_ms,
wait_for_async_insert,
async_insert_queue_flush_on_shutdown,
min_insert_block_size_rows
</code></pre>
</details>

<h3>3.2. Shard Routing</h3>

<p data-when="deployment!=sharded">Without shards, every row goes to the local <code>events</code>.</p>

<div data-when="deployment=sharded" hidden>
<p>In a sharded cluster, each row belongs on one shard, and the server that receives the insert is a replica of only one shard. <code>events_distributed</code> routes the rows:</p>

<ul>
<li><p>It computes the sharding key, <code>site_id</code>, for each row and maps it to a shard. Each shard owns as many slots as its weight, and a row goes to the slot of its key modulo the total. With two shards of weight one, the total is 2: site 42 goes to slot 42 % 2 = 0, which is shard 1, and site 7 to slot 7 % 2 = 1, which is shard 2.</p></li>
<li><p>By default, rows for the local shard, shard 1 on <code>s1-r1</code>, go straight into the local <code>events</code>.</p></li>
<li><p>Rows for other shards are written to a file on local disk, in a directory for the destination shard, and the insert completes.</p></li>
<li><p>A background sender reads each file, sends it to one replica of its shard as an insert into <code>events</code>, and deletes the file. After a failure it retries with growing delays.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-routing.svg">

<p data-when="insert=async">In async mode, <code>s1-r1</code> first buffers the insert as in <a href="#3-1-client-to-server">3.1</a>, and <code>s2-r1</code> buffers the rows from the sender again before writing them.</p>

<p>The result: the client waits only for local writes, and a shard that is down does not fail the insert. The tradeoff: rows for other shards become visible only when the sender delivers them, and they are lost if the local disk fails before that. In foreground mode, the insert sends the rows to the shards itself and waits for them.</p>

<p>With <code>internal_replication</code>, the file goes to one replica of the shard, and replication copies it to the other (<a href="#3-7-replication">3.7</a>). Without it, <code>events_distributed</code> writes the rows to every replica itself: <code>s1-r2</code> and each replica of shard 2 get a file of their own.</p>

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

<p>A part holds rows of one partition only, so one block can become several parts. The server evaluates the partition key, <code>toYYYYMM(ts)</code>, for every row and splits the block into one block per month.<span data-when="deployment!=sharded"> The three rows become a block for <code>202610</code> with two rows and a block for <code>202611</code> with one.</span><span data-when="deployment=sharded" hidden> On <code>s1-r1</code>, the two rows for site 42 become a block for <code>202610</code> and a block for <code>202611</code>. On shard 2, the row for site 7 forms a single block for <code>202610</code>.</span></p>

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

<p>Every part is sorted by the sorting key, which is what lets the primary index and merges work without sorting again. Each partition block is sorted by <code>(site_id, ts)</code> before it is written, and the sort is skipped when the block is already in order.<span data-when="deployment!=sharded"> In <code>202610</code>, the row for site 7 moves ahead of the row for site 42.</span><span data-when="deployment=sharded" hidden> On each shard, every partition block here holds a single row, so nothing moves.</span></p>

<img data-when="deployment!=sharded" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-insert-sort.svg">

<p data-when="engine=mergetree"><code>MergeTree</code> writes every row, and rows with the same key stay side by side.</p>

<p data-when="engine=replacing" hidden>By default, <code>ReplacingMergeTree</code> also applies its rule inside the block: of rows with the same key, only the one with the highest <code>ver</code> stays. This does the work of a merge early, for duplicates that arrive in the same insert. The three rows have different keys, so all of them stay. A part written this way starts at level 1 instead of 0, because it is already combined.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>optimize_on_insert
</code></pre>
</details>

<h3>3.5. Writing the Part</h3>

<p>The writer creates a temporary directory and writes the part's files there, so a half-written part is never visible. Parts with less than 10 MiB of uncompressed data are Compact, with all columns in one data file. Larger parts are Wide, with a file per column, so a query reads only the columns it needs. The parts of the three rows are Compact, and merges turn the data into Wide parts as it grows.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-part-files.svg">

<p><code>checksums.txt</code> is written last and records the size and hash of every data, mark and index file, which is how ClickHouse later recognizes a damaged part.</p>

<p>An index entry per row would make the index as large as the data. ClickHouse groups the rows of a part into granules of up to 8,192 rows and indexes only the first row of each, plus the last row of the part. A granule is the smallest unit a query reads. A <code>202610</code> part with 1,000,000 rows, as merges produce over time, is Wide and has 123 granules, since 1,000,000 / 8,192 = 122.07 rounds up to 123.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-granules.svg">

<p>In a Wide part, each column is compressed in blocks of 64 KiB to 1 MiB. For every granule, a column's marks file records which compressed block holds the granule's first row and where in the decompressed block it starts. Granules and compressed blocks do not line up: <code>duration</code> takes four bytes per row, so a granule of 8,192 rows takes 8,192 × 4 = 32,768 bytes. A block closes at the first granule boundary at or past 64 KiB, which is 2 × 32,768 = 65,536 bytes, so granules 0 and 1 share the first block, and mark 1 points to offset 32,768 inside it.</p>

<p>The result: the primary index of a billion-row table has 1,000,000,000 / 8,192 ≈ 122,071 entries, plus one for the last row, and fits in memory. The tradeoff: a query that needs a single row still reads and decompresses a whole granule.</p>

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
<li><p>The server takes the next block number from a counter shared by the whole table.</p></li>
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
<li><p>The replica asks Keeper for a block number in partition <code>202610</code>. Numbers count per partition and start at 0. The same request checks that a hash of the block's data has not been seen before.</p></li>
<li><p>It renames the temporary directory to <code>202610_0_0_<span data-when="engine=mergetree">0</span><span data-when="engine=replacing" hidden>1</span></code>.</p></li>
<li><p>In one atomic Keeper request, it adds the part to the table's log for the other replicas, records the data hash, and lists the part under its own replica.</p></li>
<li><p>Only when that request succeeds does the part become Active.</p></li>
</ul>

<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-commit-sharded-replacing.svg">

<p>The result: a client that retries after a timeout does not create duplicates, because the hash is already in Keeper and the block is skipped. Keeper keeps only recent hashes, the last 10,000 within an hour. The tradeoff: every part costs Keeper round trips. If the connection to Keeper drops mid-commit, the replica reconnects and checks whether its part reached Keeper, and the insert fails with <code>UNKNOWN_STATUS_OF_INSERT</code> only if Keeper stays unreachable.</p>

<p data-when="deployment=sharded" hidden><code>s1-r1</code> commits its two parts under <code>/clickhouse/tables/1/events</code>, and the shard 2 replica that receives the row for site 7 commits its part under <code>/clickhouse/tables/2/events</code>.</p>
</div>

<p>After each commit, the insert wakes the merge scheduler (<a href="#4-1-merge-selection">4.1</a>).</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>non_replicated_deduplication_window,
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
<li><p><code>s1-r2</code> watches the table's log. When <code>s1-r1</code> adds the entry for its new part, the watch fires.</p></li>
<li><p><code>s1-r2</code> copies the new entry into its own queue in Keeper and moves its log pointer past it.</p></li>
<li><p>For a new part, it finds a replica that has the part, downloads the files over HTTP, and checks every file against the sender's hashes.</p></li>
<li><p>It lists the part under its own replica in Keeper and marks it Active.<span data-when="deployment=sharded" hidden> On shard 2, <code>s2-r2</code> copies the parts of <code>s2-r1</code> the same way.</span></p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-replication.svg">

<p>The result: replicas converge from the log, and a replica that was offline catches up by reading the log from its pointer. The tradeoff: replication is asynchronous. The insert returns after <code>s1-r1</code> commits, so <code>s1-r2</code> can lack the part for a while. With <code>insert_quorum</code>, the insert waits until a given number of replicas have it.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>insert_quorum,
insert_quorum_timeout,
interserver_http_port
</code></pre>
</details>
</div>

<h3>3.8. Acknowledgment and Durability</h3>

<p>An acknowledgment means the part is committed, not that it is on stable storage. ClickHouse does not fsync new parts by default. A committed part can still be in the operating system's page cache, so it survives a crash of the server process, but a power loss or kernel crash can lose or damage it.<span data-when="deployment=replicated|sharded" hidden> A replica that loses a part fetches it again from another replica.</span></p>

<p data-when="insert=async">With <code>wait_for_async_insert</code> disabled, the client is acknowledged as soon as its rows are buffered, and a crash before the flush loses them.</p>

<p>At startup, the server cleans up what a crash left behind:</p>

<ul>
<li><p>It deletes leftover temporary directories. They were never committed, so no query has seen them.</p></li>
<li><p>When a merged part (<a href="#4-4-replacing-parts">4.4</a>) and its source parts are both on disk, it keeps the merged part Active and schedules the sources for removal.</p></li>
<li><p>It moves a part with missing or wrongly sized files to <code>detached</code>, and loads the parts that were merged into it instead.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-startup-sharded-replacing.svg">

<p data-when="deployment=replicated|sharded" hidden>A replica also compares its parts with its list in Keeper. It fetches the parts it is missing and detaches local parts that Keeper does not list.</p>

<p>The result: because commit is a rename, after a crash of the server process a part is either complete or a temporary directory that gets deleted. The tradeoff: inserts never wait for the disk, so after a power loss the latest parts can be lost, or damaged and detached, unless <code>fsync_after_insert</code> and <code>fsync_part_directory</code> are enabled.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>fsync_after_insert,
fsync_part_directory,
wait_for_async_insert,
max_suspicious_broken_parts
</code></pre>
</details>

<h3>4. Merges</h3>

<h3>4.1. Merge Selection</h3>

<p>Every insert adds parts, and a query has to open every part of the partitions it reads. Background merges keep the number of parts low by combining small parts into larger ones. Two more inserts add parts to <code>202610</code><span data-when="deployment=sharded" hidden> on shard 2</span>: a view of the pricing page of site 7, and the 09:05 view of site 7 sent again with a corrected duration<span data-when="engine=replacing" hidden> and <code>ver</code> 2</span>.</p>

<pre><code>INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES ('2026-10-20 18:30:00', 7, 1004, '/pricing', 20<span data-when="engine=replacing" hidden>, 1</span>);
INSERT INTO <span data-when="deployment=single">events</span><span data-when="deployment=replicated" hidden>events</span><span data-when="deployment=sharded" hidden>events_distributed</span> VALUES ('2026-10-14 09:05:00', 7, 1002, '/docs',    95<span data-when="engine=replacing" hidden>, 2</span>);
</code></pre>

<p>The merge scheduler decides what to merge:</p>

<ul>
<li><p>It looks at the active parts of each partition in block order. A merge combines a run of adjacent parts, never parts of two partitions.</p></li>
<li><p>A run qualifies only when its total is at least five times its largest part, counting each part as at least 5 MiB, so a part is merged into something much larger than itself instead of being rewritten again and again.</p></li>
<li><p>Of the qualifying runs, it picks the one that removes the most parts for the least data.</p></li>
<li><p>The merge runs on the background pool. When nothing qualifies, the scheduler waits longer before each new attempt.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-select-sharded-replacing.svg">

<p>The result: a part is merged only into a total several times its own size, which limits how often each row is rewritten. The tradeoff: <span data-when="deployment=single">a busy server</span><span data-when="deployment=replicated|sharded" hidden>a replica with many merges in its replication queue</span> limits the size of new merges, so small merges keep running while large ones wait, and parts stop growing through merges at 150 GiB.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-formula.svg">

<p>For small parts, the required factor is 5 − 3 × (age − 10 s) / 3,590 s, where age is the age of the youngest part, so it falls from five at 10 seconds to two at one hour. It falls faster in a partition with more than ten parts. The three small parts of <code>202610</code> count as 5 MiB each, so their ratio is (3 × 5 MiB) / 5 MiB = 3. The factor reaches three at 10 + 3,590 × 2/3 ≈ 2,403 seconds, about 40 minutes after the last insert, and the parts merge into <code><span data-when="deployment=single">202610_1_4_</span><span data-when="deployment=replicated" hidden>202610_0_2_</span><span data-when="deployment=sharded" hidden>202610_0_2_</span><span data-when="engine=mergetree">1</span><span data-when="engine=replacing" hidden>2</span></code>.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>max_bytes_to_merge_at_max_space_in_pool,
max_parts_to_merge_at_once,
merge_selector_base,
background_pool_size,
background_merges_mutations_concurrency_ratio,
max_replicated_merges_in_queue
</code></pre>
</details>

<h3>4.2. Merge Assignment</h3>

<p data-when="deployment=single">A single server selects and runs its own merges.</p>

<div data-when="deployment=replicated|sharded" hidden>
<p>Replicas must merge the same parts into the same result, or their sets of parts drift apart. Merges go through the log, like new parts:</p>

<ul>
<li><p>Any replica can select a merge, from the parts it has listed in Keeper.</p></li>
<li><p>It writes the merge to the table's log. Keeper accepts the write only if no other merge or mutation entry was added to the log since the replica read it, so two replicas cannot add conflicting merges.</p></li>
<li><p>Every replica, the one that selected the merge included, reads the entry into its queue and runs the same merge on its own copy of the parts.</p></li>
</ul>

<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-assign-sharded-replacing.svg">

<p>The result: replicas end up with identical parts, and each spends its own CPU instead of sending data over the network. The tradeoff: every replica does the merge work. A replica that misses a source part downloads the merged part instead, and so does one that finds an old, large merge already done elsewhere.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>always_fetch_merged_part,
prefer_fetch_merged_part_time_threshold,
prefer_fetch_merged_part_size_threshold,
execute_merges_on_single_replica_time_threshold
</code></pre>
</details>
</div>

<h3>4.3. Rows with the Same Key</h3>

<p>A merge reads its source parts in sorting-key order and writes one sorted part. This is where the engines differ: the engine decides what happens to rows with equal keys. The two views of site 7 at 09:05 share the key <code>(7, 2026-10-14 09:05:00)</code>.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-rows-sharded-replacing.svg">

<p data-when="engine=mergetree"><code>MergeTree</code> keeps both. Its sorting key orders the rows but does not make them unique, so a query sees both views.</p>

<p data-when="engine=replacing" hidden><code>ReplacingMergeTree</code> keeps only the row with the highest <code>ver</code>, so the view with duration 95 replaces the one with 12. This happens only to rows that meet in the same merge. Duplicates stay until one merge covers all the parts that hold them, and rows in different partitions are never combined.</p>

<p>Large merges into Wide parts, with at least 131,072 rows and 11 columns outside the sorting key, sort the key columns first and then copy the other columns one at a time, to keep memory low. The merges of <code>events</code> are too small for that and read all columns together.</p>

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
<li><p>A cleanup thread deletes an Outdated part when no query holds it and eight minutes have passed. The thread runs every 30 seconds to 5 minutes.<span data-when="deployment=replicated|sharded" hidden> The replica also removes it from its list in Keeper.</span></p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-merge-states-sharded-replacing.svg">

<p>The result: queries never see a half-finished merge and never lose a part they are reading.</p>

<p>When inserts outpace merges, the number of active parts grows. ClickHouse slows inserts down when a partition reaches 1,000 active parts and rejects them at 3,000 with <code>TOO_MANY_PARTS</code>, unless the partition's parts average over 1 GiB. <code>OPTIMIZE TABLE events FINAL</code> forces each partition into one part, regardless of the 150 GiB limit.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>old_parts_lifetime,
parts_to_delay_insert,
parts_to_throw_insert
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

<p>A query goes through four stages: the parser builds a syntax tree, the analyzer resolves names and types into a query tree, the planner turns it into a plan of steps, and optimization passes rewrite the plan. Two rewrites matter here. The <code>WHERE</code> conditions are handed to the read step, which uses them to skip parts and granules (<a href="#5-4-partition-pruning-and-primary-index">5.4</a>), and they become a <code>PREWHERE</code>, which reads columns in steps (<a href="#5-5-reading-and-execution">5.5</a>).</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-plan.svg">

<p>The plan becomes a pipeline of processors, run by a pool of threads, one per CPU core by default. A large read splits into up to one stream per thread, and each stream aggregates its own rows before the results are combined. A small read, like this one, runs as a single stream.</p>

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
<li><p>It sends the query to every shard, even though only shard 2 has rows for site 7, because skipping shards is off by default.</p></li>
<li><p>For each shard it picks one replica: the local one when this server belongs to the shard, otherwise the replica with the fewest recent errors, and a random one when several are tied. Replicas that lag five minutes or more behind are skipped.</p></li>
<li><p>Each shard runs the query on its local <code>events</code> up to an intermediate state of the aggregation and returns those states instead of rows.</p></li>
</ul>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-shards.svg">

<p>The result: only small partial results cross the network. The tradeoff: every shard works on every query. With <code>optimize_skip_unused_shards</code>, the condition on the sharding key sends this query to shard 2 only.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>optimize_skip_unused_shards,
load_balancing,
prefer_localhost_replica
</code></pre>
</details>
</div>

<h3>5.3. Part Snapshot</h3>

<p>Inserts and merges change the set of parts while a query runs. When the query opens <code>events</code>, it takes a snapshot of the Active parts and holds a reference to each. It reads only those parts, so parts committed later are invisible to it, and parts replaced during the query stay on disk at least until it ends.</p>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-snapshot-sharded-replacing.svg">

<p>The result: each query reads a consistent set of parts. The list of parts is locked only while it is copied, so inserts and merges continue during the read.</p>

<h3>5.4. Partition Pruning and Primary Index</h3>

<p>Most of a query's speed comes from data it does not read. Pruning works at two levels. First, whole parts: each part records its partition value and the earliest and latest <code>ts</code> it holds, so the October condition rules out the <code>202611</code> part without opening it.</p>

<p>Then granules inside each remaining part. <code>site_id = 7</code> fixes the first key column and the October range bounds the second, so a binary search over the primary index finds the first and last granule that can hold matching rows.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-pk.svg">

<p>On the 1,000,000-row part from <a href="#3-5-writing-the-part">3.5</a>, the search keeps granules 1 to 3. Granule 1 starts with site 3 and is still kept, because its last rows can be site 7: the index only knows where each granule starts. The tradeoff: a condition that skips the first key column, such as one on <code>ts</code> alone, cannot use a binary search. It can rule out only granules whose first and next keys have the same <code>site_id</code>, so it skips little when each site spans few granules.</p>

<h3>5.5. Reading and Execution</h3>

<p>A large read is split across threads in tasks of at least 24 granules, the larger of 163,840 rows / 8,192 = 20 granules and 240 MiB / 10 MiB = 24 granules, and a thread that finishes early takes work from another. The three granules here are a small read and run on one thread. For each granule, the reader uses the column's mark to find the compressed block, decompresses it, and reads from the granule's offset.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-read.svg">

<p>The <code>PREWHERE</code> from <a href="#5-1-parse-analyze-and-plan">5.1</a> runs as one step per condition column. The read takes <code>ts</code> and keeps the rows in October, then reads <code>site_id</code> for the granules that still have rows, then reads <code>duration</code> only for granules with a matching row. <code>user_id</code> and <code>url</code> are never read. This saves the most when a condition rejects every row of a granule, because the later columns of that granule are never read.</p>

<h3>5.6. Rows Not Yet Combined and FINAL</h3>

<p data-when="engine=mergetree"><code>MergeTree</code> does not combine rows and does not support <code>FINAL</code>, so the query counts both views of 09:05, before and after merges: 3 views and an average of (12 + 95 + 20) / 3 = 42.33 seconds.</p>

<div data-when="engine=replacing" hidden>
<p><code>ReplacingMergeTree</code> combines rows only when parts merge. Before the merge, the 09:05 view is in two parts, and the query counts it twice.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-query-final.svg">

<p><code>FINAL</code> makes the read do the merge's work. Rows from parts whose key ranges overlap are combined on the fly with the same rule as a merge, within each partition, and ranges that overlap nothing are read as they are when their part has level 1 or higher, because such a part is already combined. The result: correct counts before merges finish, 2 views and an average of (95 + 20) / 2 = 57.5 seconds. The tradeoff: the cost grows with the amount of overlapping data, and without <code>FINAL</code> the result is exact only after the partition is fully merged.<span data-when="deployment=sharded" hidden> Rows with the same key are always on the same shard, because <code>site_id</code> is the sharding key, so <code>FINAL</code> on each shard is enough.</span></p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>final,
do_not_merge_across_partitions_select_final,
enable_automatic_decision_for_merging_across_partitions_for_final
</code></pre>
</details>
</div>

<h3>5.7. Combining Shard Results</h3>

<p data-when="deployment!=sharded">The query runs on one server, so there are no shard results to combine.</p>

<p data-when="deployment=sharded" hidden>The initiator merges the partial states it receives from the shards. <code>avg</code> travels as a sum and a count, so the average is computed only after the states of all shards are combined: shard 2 reports a sum of 12 + 95 + 20 = 127 seconds and a count of 3, shard 1 reports nothing, and the initiator computes 127 / 3 = 42.33.</p>

<h3>6. Updates and Deletes</h3>

<p>Changing a row means writing new data, because parts are immutable. ClickHouse can rewrite parts, mark rows as deleted, or drop whole parts, and each costs less than the one before.<span data-when="engine=replacing" hidden> With <code>ReplacingMergeTree</code>, an update can also be a plain insert (<a href="#6-2-lightweight-deletes-and-updates">6.2</a>).</span></p>

<h3>6.1. Mutations</h3>

<p><code>ALTER TABLE ... UPDATE</code> and <code>ALTER TABLE ... DELETE</code> change existing rows, and a mutation carries out the change in the background:</p>

<pre><code>ALTER TABLE events<span data-when="deployment=sharded" hidden> ON CLUSTER main</span> UPDATE url = '/docs/start' WHERE url = '/docs';
</code></pre>

<ul>
<li><p>The mutation gets a version number from the same counter as block numbers.<span data-when="deployment=single"> It is stored in a file in the table directory.</span><span data-when="deployment=replicated" hidden> It is stored in Keeper, with a number for each partition.</span><span data-when="deployment=sharded" hidden> It is stored in Keeper, with a number for each partition.</span></p></li>
<li><p>Every part whose data is older than that version is processed. Parts with matching rows are rewritten, and the others are hardlinked under the new name. Parts inserted later have higher block numbers and are left alone.</p></li>
<li><p>Each affected part is rewritten into a new part whose name ends with the mutation version. In a Wide part, only the changed columns are written and the other files are hardlinked. A Compact part, and any <code>ALTER TABLE ... DELETE</code>, rewrites every column.</p></li>
<li><p>The new part replaces the old one the same way a merged part does.</p></li>
</ul>

<img data-when="deployment=single;engine=mergetree" class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-single-mergetree.svg">
<img data-when="deployment=single;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-single-replacing.svg">
<img data-when="deployment=replicated;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-replicated-mergetree.svg">
<img data-when="deployment=replicated;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-replicated-replacing.svg">
<img data-when="deployment=sharded;engine=mergetree" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-sharded-mergetree.svg">
<img data-when="deployment=sharded;engine=replacing" hidden class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-mutation-sharded-replacing.svg">

<p>The result: the statement returns immediately, and the change appears part by part as the rewrites finish. The tradeoff: changing one row rewrites every part that can hold it, so mutations suit rare, bulk changes.<span data-when="deployment=replicated|sharded" hidden> The replica that runs the statement adds the mutation to Keeper. A replica that selects merges then writes a rewrite entry for each part to the log, and every replica runs them.</span><span data-when="deployment=sharded" hidden> <code>events_distributed</code> does not accept mutations, so they run on <code>events</code> with <code>ON CLUSTER</code>.</span></p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>mutations_sync,
number_of_mutations_to_delay,
number_of_mutations_to_throw
</code></pre>
</details>

<h3>6.2. Lightweight Deletes and Updates</h3>

<p><code>DELETE FROM events WHERE ...</code> marks rows instead of removing them. It runs as a mutation that writes one hidden column, <code>_row_exists</code>, with 0 for every deleted row. In a Wide part, every other file is hardlinked, so the delete writes one small column per part.</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-lightweight-delete.svg">

<p>Queries skip marked rows right away, and the rows disappear for good the next time the part is merged. By default, the statement waits until the marks are written<span data-when="deployment=replicated|sharded" hidden> on every replica</span>.<span data-when="deployment=sharded" hidden> On a sharded cluster, it runs on <code>events</code> with <code>ON CLUSTER</code>.</span></p>

<p><code>UPDATE events SET ...</code> writes a small patch part that holds only the new values, and queries apply patches on read until a merge applies them for good. <code>events</code> as defined does not support it: the table needs <code>enable_block_number_column</code> and <code>enable_block_offset_column</code>, which add hidden columns for the position of each row, and both are off by default.</p>

<p data-when="engine=replacing" hidden>With <code>ReplacingMergeTree</code>, an update is an insert of the row with a higher <code>ver</code>, like the corrected 09:05 view in <a href="#4-1-merge-selection">4.1</a>. A delete works the same way with an <code>is_deleted</code> column, which the table has to declare: a row inserted with <code>is_deleted = 1</code> wins like any newer version, and queries with <code>FINAL</code> skip it.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>lightweight_deletes_sync,
enable_block_number_column,
enable_block_offset_column
</code></pre>
</details>

<h3>6.3. Dropping Partitions and TTL</h3>

<p>The cheapest delete removes whole parts. <code>ALTER TABLE events DROP PARTITION 202501</code> takes every part of a month out of the active set in one step, without reading any rows, and cleanup deletes the files later.<span data-when="deployment=replicated|sharded" hidden> The drop goes through the log, so every replica drops the same parts.</span></p>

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

<p>Fast disks are small and large disks are slow, so ClickHouse lets a table spread its parts over several. A storage policy lists volumes in order, and each volume is a group of disks. Without a storage configuration, there is one volume, <code>default</code>, with one local disk at <code>/var/lib/clickhouse/</code>, and every part so far lives there. A table can switch only to a policy that keeps the volumes of its current one, so a policy such as <code>hot_cold</code> keeps <code>default</code> as its first volume:</p>

<pre><code>ALTER TABLE events<span data-when="deployment!=single" hidden> ON CLUSTER main</span> MODIFY SETTING storage_policy = 'hot_cold';
</code></pre>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-policy.svg">

<ul>
<li><p>An insert writes its part to the first volume with room, and spreads parts across the disks of that volume in turn. A merge never writes to a volume before the volumes of its source parts.</p></li>
<li><p>A volume can cap the size of a part, so large merged parts go to the next volume.</p></li>
<li><p>When the policy has several volumes, a background task keeps 10% of each disk free, except on the last volume, by moving its largest parts to the next volume.</p></li>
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

<p>Objects are never modified. Writing a file creates a new object, and renaming a part moves only local metadata files. Hardlinks, which mutations use for unchanged files, become reference counts in the metadata.</p>

<p>The tradeoff: the local metadata is the only map from parts to objects, so losing the local disk loses this server's copy of the table even though the data is still in the bucket. On a single server, that is the whole table. Each replica also writes its own copy of every object, because sharing objects between replicas, zero-copy replication, is experimental and off by default.</p>

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>allow_remote_fs_zero_copy_replication,
metadata_type (disk config)
</code></pre>
</details>

<h3>7.3. TTL Moves</h3>

<p>Recent data is queried most, so older parts can live on cheaper storage:</p>

<pre><code>ALTER TABLE events<span data-when="deployment!=single" hidden> ON CLUSTER main</span> MODIFY TTL ts + INTERVAL 30 DAY TO VOLUME 'cold';
</code></pre>

<p>A move rule applies to whole parts: a part moves when its newest row passes the TTL, so rows of one part never end up on two volumes. On 2026-11-20, the merged <code>202610</code> part, whose newest view is from 2026-10-20, moves to <code>cold</code>, because 2026-10-20 + 30 days = 2026-11-19 has passed. The <code>202611</code> part, whose newest view is from 2026-11-02, stays until 2026-11-02 + 30 days = 2026-12-02.<span data-when="deployment=sharded" hidden> On shard 1, the <code>202610</code> part holds only the 2026-10-14 view of site 42 and moves on 2026-10-14 + 30 days = 2026-11-13.</span></p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-ttl.svg">

<p>Parts are moved by the same background task that keeps disks free. A part that has already expired when it is inserted goes straight to the destination, and a merge writes its result there too.</p>

<h3>7.4. Caches</h3>

<p>Reading from disk, and even more from object storage, is slow compared to memory, so each server keeps several independent caches, from whole query results down to pieces of remote files:</p>

<img class="center-image-0 center-image-100" src="./assets/img/posts/clickhouse/clickhouse-storage-caches.svg">

<details class="text-container"><summary class="p"> &nbsp;Relevant Settings</summary>
<pre><code>use_query_cache,
use_query_condition_cache,
use_primary_key_cache,
mark_cache_size,
use_uncompressed_cache,
page_cache_max_size,
cache disk (server config)
</code></pre>
</details>

<h3>8. End to End</h3>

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

<p><span data-when="deployment=sharded" hidden><code>s1-r1</code> routes the 09:05 view to shard 2. </span>The view is <span data-when="insert=async">buffered, </span>split into the <code>202610</code> block, sorted, and written as a temporary part, then committed<span data-when="deployment=replicated|sharded" hidden> through Keeper and copied to the second replica</span>. Two later inserts add parts, and a merge combines the three into one, where <span data-when="engine=mergetree"><code>MergeTree</code> keeps both versions of the view</span><span data-when="engine=replacing" hidden><code>ReplacingMergeTree</code> keeps only the version with <code>ver</code> 2</span>. A query reads only the merged part, and cleanup removes the source parts when no query holds them.</p>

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

