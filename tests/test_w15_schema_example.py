"""The handbook example exercises actual DDL and backup restore without MySQL."""
from scripts.w15_schema_change_example import run_example


def test_handbook_example_proves_create_all_does_not_add_existing_columns():
    result = run_example()
    assert result['status'] == 'PASS'
    assert result['create_all_added_existing_column'] is False
    assert result['old_model_checksum'] != result['new_model_checksum']
    assert result['post_migration_differences'] == []
    assert len(result['explicit_ddl']) == 3


def test_handbook_example_preserves_rows_and_restores_exact_original_schema():
    result = run_example()
    assert result['preserved_rows'] == 1
    assert result['restore_differences'] == []
    assert result['restored_tables'] == ['w15_example_records']
    assert result['restored_original_row'] is True
    assert result['production_accessed'] is False
