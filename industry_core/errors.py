"""Public, credential-free failure semantics for CLI and application callers."""
class IndustryError(Exception):
    exit_code = 1
    code = 'industry_failure'

    def as_dict(self):
        return {'status': 'failed', 'error_code': self.code, 'message': str(self)}


class InputError(IndustryError):
    exit_code = 2
    code = 'invalid_input'


class IntegrityError(IndustryError):
    code = 'integrity_failure'


class GateError(IndustryError):
    code = 'acceptance_failure'


class StageUnavailable(IndustryError):
    code = 'stage_not_implemented'
