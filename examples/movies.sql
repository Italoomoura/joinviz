-- Movies made by US companies since 2005, with a given keyword and an info type.
-- Schema in the style of the IMDB data used by the Join Order Benchmark.
SELECT MIN(t.title) AS movie_title
FROM title AS t
JOIN movie_companies AS mc ON mc.movie_id = t.id
JOIN company_name AS cn ON cn.id = mc.company_id
JOIN movie_keyword AS mk ON mk.movie_id = t.id
JOIN keyword AS k ON k.id = mk.keyword_id
JOIN movie_info AS mi ON mi.movie_id = t.id
JOIN info_type AS it ON it.id = mi.info_type_id
WHERE cn.country_code = '[us]'
  AND k.keyword = 'sequel'
  AND it.info = 'rating'
  AND t.production_year >= 2005;
