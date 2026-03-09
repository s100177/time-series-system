from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from sqlalchemy import create_engine, text

from app.pipeline.exceptions import DataLoadError, DataValidationError
from app.pipeline.types import APIPaginationConfig, DataSourceConfig


class DataLoader:
    def load(self, config: DataSourceConfig) -> pd.DataFrame:
        chunks = list(self.iter_load(config))
        if not chunks:
            return pd.DataFrame()
        if len(chunks) == 1:
            return chunks[0]
        return pd.concat(chunks, ignore_index=True)

    def iter_load(self, config: DataSourceConfig) -> Iterator[pd.DataFrame]:
        match config.source_type:
            case "csv":
                yield from self._iter_csv(config)
            case "excel":
                yield from self._iter_excel(config)
            case "database":
                yield from self._iter_database(config)
            case "api":
                yield from self._iter_api(config)
            case _:
                raise DataValidationError(f"Unsupported data source type: {config.source_type}")

    def _iter_csv(self, config: DataSourceConfig) -> Iterator[pd.DataFrame]:
        path = self._require_path(config.path, source_type="csv")
        try:
            if config.chunk_size:
                for chunk in pd.read_csv(path, chunksize=config.chunk_size, dtype=config.dtype):
                    yield chunk
                return
            yield pd.read_csv(path, dtype=config.dtype)
        except Exception as exc:
            raise DataLoadError(f"Failed to load CSV data from '{path}'.") from exc

    def _iter_excel(self, config: DataSourceConfig) -> Iterator[pd.DataFrame]:
        path = self._require_path(config.path, source_type="excel")
        try:
            frame = pd.read_excel(path, sheet_name=config.sheet_name, dtype=config.dtype)
        except Exception as exc:
            raise DataLoadError(f"Failed to load Excel data from '{path}'.") from exc
        yield from self._slice_frame(frame, config.chunk_size)

    def _iter_database(self, config: DataSourceConfig) -> Iterator[pd.DataFrame]:
        if not config.connection_uri:
            raise DataValidationError("Database sources require 'connection_uri'.")
        if not config.query and not config.table_name:
            raise DataValidationError("Database sources require either 'query' or 'table_name'.")

        engine = create_engine(config.connection_uri)
        try:
            with engine.connect() as connection:
                if config.query:
                    query = text(config.query)
                    if config.chunk_size:
                        yield from pd.read_sql_query(
                            sql=query,
                            con=connection,
                            params=config.params,
                            chunksize=config.chunk_size,
                        )
                        return
                    yield pd.read_sql_query(sql=query, con=connection, params=config.params)
                    return

                if config.chunk_size:
                    yield from pd.read_sql_table(
                        table_name=config.table_name,
                        con=connection,
                        chunksize=config.chunk_size,
                    )
                    return
                yield pd.read_sql_table(table_name=config.table_name, con=connection)
        except Exception as exc:
            raise DataLoadError("Failed to load database data.") from exc
        finally:
            engine.dispose()

    def _iter_api(self, config: DataSourceConfig) -> Iterator[pd.DataFrame]:
        if not config.url:
            raise DataValidationError("API sources require 'url'.")

        if config.chunk_size or config.pagination:
            pagination = config.pagination or APIPaginationConfig(page_size=config.chunk_size or 1000)
            yield from self._iter_api_paginated(config, pagination)
            return

        yield self._request_api_frame(config=config, params=config.params)

    def _iter_api_paginated(
        self,
        config: DataSourceConfig,
        pagination: APIPaginationConfig,
    ) -> Iterator[pd.DataFrame]:
        current_page = pagination.start_page
        for _ in range(pagination.max_pages):
            params: dict[str, Any] = {
                **config.params,
                pagination.page_param: current_page,
                pagination.page_size_param: pagination.page_size,
            }
            frame = self._request_api_frame(config=config, params=params, results_path=pagination.results_path)
            if frame.empty:
                break
            yield frame
            if len(frame) < pagination.page_size:
                break
            current_page += 1

    def _request_api_frame(
        self,
        config: DataSourceConfig,
        params: dict[str, Any],
        results_path: tuple[str, ...] | None = None,
    ) -> pd.DataFrame:
        try:
            response = requests.request(
                method=config.request_method,
                url=config.url or "",
                headers=config.headers,
                params=params,
                timeout=config.request_timeout,
            )
            response.raise_for_status()
            payload = response.json()
            records = self._extract_api_records(payload, results_path, config.json_normalize_record_path)
            return pd.DataFrame.from_records(records)
        except Exception as exc:
            raise DataLoadError(f"Failed to load API data from '{config.url}'.") from exc

    @staticmethod
    def _extract_api_records(
        payload: Any,
        results_path: tuple[str, ...] | None,
        json_normalize_record_path: str | None,
    ) -> list[dict[str, Any]]:
        data = payload
        for key in results_path or ():
            if not isinstance(data, dict):
                break
            data = data.get(key, [])

        if json_normalize_record_path:
            normalized = pd.json_normalize(data, record_path=json_normalize_record_path)
            return normalized.to_dict(orient="records")

        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            return [data]
        raise DataValidationError("API response did not contain tabular records.")

    @staticmethod
    def _slice_frame(frame: pd.DataFrame, chunk_size: int | None) -> Iterator[pd.DataFrame]:
        if not chunk_size:
            yield frame
            return
        for start in range(0, len(frame), chunk_size):
            yield frame.iloc[start : start + chunk_size].reset_index(drop=True)

    @staticmethod
    def _require_path(path: Path | None, source_type: str) -> Path:
        if path is None:
            raise DataValidationError(f"{source_type} sources require 'path'.")
        return path
