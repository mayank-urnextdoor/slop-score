# Fixing the flaky upload test

The upload test failed about one run in twenty. I spent a morning on it.

It turned out the test server closed idle connections after five seconds, and our client reused a pooled connection that the server had already dropped. The retry logic should have caught that. It didn't, because the error came back as a reset rather than a timeout, and we only retried timeouts.

So the fix is two lines: treat connection resets as retryable, and lower the pool's idle timeout below the server's. I also added a test that kills the connection mid-request. That one fails reliably without the patch, which is what you want from a regression test.

Next week I want to look at why the pool defaults differ between staging and CI. Probably an old env var.
