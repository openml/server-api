# Migration
The Python reimplementation provides the same endpoints as the old API, which are
largely functioning the same way. However, there are a few major deviations:

 * Use of typed JSON: e.g., when a value represents an integer, it is returned as integer.
 * Lists when multiple values are possible: if a field can have none, one, or multiple entries (e.g., authors), we always return a list.
 * Restriction or expansion of input types as appropriate.
 * Standardizing authentication and access messages, and consistently execute those checks
  before fetching data or providing error messages about the data.
 * Authentication is handled through the HTTP headers.
 * Errors are returned in the [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) standard, and HTTP status codes may be changed to be more semantically appropriate.

The list above is not exhaustive. Minor changes include, for example, bug fixes and the removal of unnecessary nesting.
There may be undocumented changes, especially in edge cases which may not have occurred in the test environment.
As the PHP API was underspecified, the re-implementation is based on a mix of reading old code and probing the API.
If there is a behavioral change which was not documented but affects you, please [open a bug report](https://github.com/openml/server-api/issues/new?assignees=&labels=bug%2C+triage&projects=&template=bug-report.md&title=). Also feel free to open an issue on the issue tracker if you feel that we made a mistake with a decision on e.g., a new status code.

It is possible this migration guide is out of sync for endpoints not yet deployed to production (currently that includes them all).
Before an endpoint is deployed to production we will ensure that the documentation is up-to-date to the best of our knowledge.

## Standardized Errors
The Python-based API will return different HTTP status codes depending on the error (for example, returning `404 NOT FOUND` if a requested dataset does not exist).
Moreover, the body of the response will contain a JSON body that adheres to the RFC9457 standard.

### Error Response Body

Take for example the "Dataset not found" response for trying to access a dataset that does not exist.

```diff title="CURL Commands"
curl -i https://www.openml.org/api/v1/json/data/1000000
- HTTP/1.1 412 Precondition Failed
- ...
- {"error":{"code":"111","message":"Unknown dataset"}}

+ HTTP/1.1 404 Not Found
+ ...
+ {"type":"https://openml.org/problems/dataset-not-found","title":"Dataset Not Found","status":404,"detail":"No dataset with id 100000 found.","code":"111"}
```

As per the RFC9457 standard, the `type` field now includes the unique identifier for the error in the form of a URI.
You will notice that the response still contains a `code` of "111" (though as a top level property not embedded in the "error" scope).

The `title` field is a human readable summary of the general issue and the `detail` field may provide additional information for the specific request.
The URIs provided through `type` _will_ be resolvable in the future, providing a page with more information.

!!! warning

    The`code` field is only included to support the migration of clients, but should be considered **deprecated**. Prefer to use the `type` field to identify the error.


!!! info

    In some cases the JSON endpoints previously returned XML ([example](https://github.com/openml/OpenML/issues/1200)), the new API always returns JSON.

For unexpected server errors (`500`), the response also contains a `request_id`. Please include it when you report the error.

### HTTP Status Codes
There are several cases where the PHP server did not provide semantically correct status codes.
The Python server aims to correct that.
The errors that changed which are most likely to occur are probably errors when there is no result, or when the input is incorrect.


For not being able to resolve an identifier ("dataset not found"):

```diff title="HTTP Header"
- 412 Precondition Failed
+ 404 Not Found
```

When authentication is required but not provided or not valid:

```diff title="HTTP Header"
- 412 Precondition Failed
+ 401 Unauthorized
```

For incorrect input (e.g., providing a string instead of an integer identifier):

```diff title="HTTP Header"
- 412 Precondition Failed
+ 422 Unprocessable Entity
```

!!! warning "Input validation has been added to many end points"

    There are endpoints which previously did not validate input, but now enforce input constraints.
    Constraints for each endpoint parameter are documented in the API docs.

## Authentication

For endpoints that require authentication, the API key should now be specified through a `X-API-Key` field in the HTTP header.


```diff title="Authentication"
- curl https://www.openml.org/api/v1/xml/data/1?api_key=YOUR_API_KEY
+ curl https://www.openml.org/api/v2/datasets/1 -H 'X-API-Key: YOUR_API_KEY'
```

## Endpoint Specific Notes

!!! warning

    As we develop the REST API, we may make more changes.
    Notes in this section are likely _currently_ out of date,
    but will be updated before a production-ready release.

### Datasets

#### `GET /{dataset_id}`
 - Dataset format names are normalized to be all lower-case
   (`"Sparse_ARFF"` ->  `"sparse_arff"`).
 - Non-`arff` datasets will not incorrectly have a `"parquet_url"` ([openml#1189](https://github.com/openml/OpenML/issues/1189)).
 - If `"creator"` contains multiple comma-separated creators it is always returned
   as a list, instead of it depending on the quotation used by the original uploader.
 - For (some?) datasets that have multiple values in `"ignore_attribute"`, this field
   is correctly populated instead of omitted.
 - Processing date is formatted with a `T` in the middle:
  ```diff title="processing_date"
  - "2019-07-09 15:22:03"
  + "2019-07-09T15:22:03"
  ```
 - Fields which may contain lists of values (e.g., `creator`, `contributor`) now always
  returns a list (which may also be empty or contain a single element).
 - Fields without a set value are no longer automatically removed from the response.

#### `GET /data/list/{filters}`

The endpoint now accepts the filters in the body of the request, instead of as query parameters.
```diff
-  curl -d '' 127.0.0.1:8002/api/v1/json/data/list/status/active
+ curl -X 'POST' 'http://localhost:8001/v1/datasets/list' \
+  -H 'Content-Type: application/json' \
+  -d '{}'
```
This endpoint is now also available via a `POST` request, and will exhibit the same behavior
regardless of how it is accessed.

When accessing this endpoint when authenticated as administrator, it now correctly
includes datasets which are private.

The `limit` and `offset` parameters can now be used independently, you no longer need
to provide both if you wish to set only one.

#### `POST /datasets/tag`

???+ warning "This endpoint is deprecated"

    The new tag endpoint is `POST` `/datasets/{identifier}/tags`.
    The dataset identifier is provided as part of the path, the tag is still provided in the body.
    This endpoint is provided for easier migration in case the response matters to you.

When successful, the "tag" property in the returned response is now always a list, even if only one tag exists for the entity.
For example, after tagging dataset 21 with the tag `"foo"`:
```diff
{
   data_tag": {
      "id": "21",
-      "tag": "foo"
+      "tag": ["foo"]
   }
}
```

### Setups

#### `GET /{id}`
The endpoint behaves almost identically to the PHP implementation. Note that fields representing integers like `setup_id` and `flow_id` are returned as integers instead of strings to align with typed JSON. Also, if a setup has no parameters, the `parameter` field is omitted entirely from the response.

#### `POST /setup/tag` and `POST /setup/untag`
When successful, the "tag" property in the returned response is now always a list, even if only one tag exists for the entity. When removing the last tag, the "tag" property will be an empty list `[]` instead of being omitted from the response.

### Studies

#### `GET /{id_or_alias}`

Old-style "legacy" studies which are solely based on tags are no longer supported.

??? info "Affected Legacy Studies"

    Only 24 old studies were affected by this change, listed below.
    There is currently not yet a migration plan for these studies.

    | id	| name|
    | --: | :-- |
    |1	|A large-scale comparison of classification algorit...|
    |2	|Fast Algorithm Selection using Learning Curves|
    |3	|Multi-Task Learning with a Natural Metric for Quan...|
    |5	|Local and Global Feature Selection on Multilabel T...|
    |7	|Massive machine learning experiments using mlr and...|
    |8	|Decision tree comparaison|
    |10|	Collaborative primer|
    |11|	Having a Blast: Meta-Learning and Heterogeneous En...|
    |12|	Subspace Clustering via Seeking Neighbors with Min...|
    |13|	Meta-QSAR: learning how to learn QSARs|
    |17|	Subgroup Discovery|
    |20|	Mythbusting data mining urban legends through larg...|
    |22|	Identifying critical paths in undergraduate progra...|
    |24|	OpenML R paper|
    |25|	Bernd Demo Study for Multiclass SVMs OML WS 2016|
    |27|	Compare three different SVM versions of R package ...|
    |30|	OpenML Paper Study|
    |31|	Iris Data set Study|
    |32|	Data Streams and more|
    |34|	Massively Collaborative Machine Learning|
    |37|	Speeding up Algorithm Selection via Meta-learning ...|
    |38|	Performance of new ctree implementations on classi...|
    |41|	ASLib OpenML Scenario|
    |50|	Hyper-parameter tuning of Decision Trees|
    |51|	ensemble on diabetes	|

### Flows

#### `GET /flows/{id}`
Parameter fields without a value (`default_value`, `data_type`, `description`) are `null` instead of `[]`.
Empty fields like `custom_name`, `dependencies`, or `tag` are returned as `null` or `[]` instead of being omitted.

#### `GET /flow/exists/{name}/{external_version}/`
Behavior has changed slightly. When a flow is found:

```diff
- { "flow_exists": { "exists": "true", "flow_id": "123" } }
+ { "flow_id": 123 }
```

and when a flow is not found:
```diff
- { "flow_exists": { "exists": "false", "flow_id": "-1" } }
+ { "detail": "Flow not found." }
```
and the HTTP header status code is `404` (NOT FOUND) instead of `200` (OK).

In the future the successful case will more likely just return the flow immediately instead (see #170).

### Others

#### `GET /estimationprocedure/list`
The `ttid` field has been renamed to `task_type_id`.
All values are now typed.
Outer levels of nesting have been removed.

#### `GET /evaluationmeasures/list`
Outer levels of nesting have been removed.
