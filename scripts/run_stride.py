"""Presenta las descripciones y los resultados reales de unittest en español."""
import inspect
import sys
import unittest


class StrideResult(unittest.TextTestResult):
    def getDescription(self, test):
        method = getattr(test, getattr(test, '_testMethodName', ''), None)
        return inspect.getdoc(method) or str(test)

    def addSuccess(self, test):
        unittest.TestResult.addSuccess(self, test)
        self.stream.writeln('APROBADA\n')

    def addFailure(self, test, error):
        unittest.TestResult.addFailure(self, test, error)
        self.stream.writeln('FALLIDA\n')

    def addError(self, test, error):
        unittest.TestResult.addError(self, test, error)
        self.stream.writeln('ERROR\n')


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.discover('tests', pattern='test_stride.py')
    result = unittest.TextTestRunner(verbosity=2, resultclass=StrideResult).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
